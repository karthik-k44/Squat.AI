from __future__ import annotations

from typing import Any

import cv2
import numpy as np


def _auto_detect_bar_center(
    bgr_frame: np.ndarray,
    shoulder_norm: dict[str, Any] | None,
) -> tuple[float, float, float] | None:
    """
    Attempt to locate a circular barbell plate / bar end-cap near the shoulder zone.
    Returns (x_px, y_px, confidence) or None if no plausible circle is found.
    """
    h, w = bgr_frame.shape[:2]
    gray = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (9, 9), 2)

    if shoulder_norm is not None:
        sx = int(shoulder_norm["x"] * w)
        sy = int(shoulder_norm["y"] * h)
        roi_r = int(min(w, h) * 0.28)
        x0 = max(0, sx - roi_r)
        y0 = max(0, sy - roi_r)
        x1 = min(w, sx + roi_r)
        y1 = min(h, sy + roi_r)
    else:
        sx, sy = w // 2, h // 3
        x0, y0, x1, y1 = 0, 0, w, int(h * 0.7)

    roi = gray[y0:y1, x0:x1]
    if roi.size < 1000:
        return None

    min_r = max(6, int(min(w, h) * 0.015))
    max_r = max(min_r + 10, int(min(w, h) * 0.20))

    circles = cv2.HoughCircles(
        roi,
        cv2.HOUGH_GRADIENT,
        dp=1.2,
        minDist=max(20, min_r * 2),
        param1=100,
        param2=36,
        minRadius=min_r,
        maxRadius=max_r,
    )
    if circles is None or len(circles) == 0:
        return None

    best = None
    best_score = -1.0
    for cx, cy, _r in circles[0]:
        gx = x0 + float(cx)
        gy = y0 + float(cy)
        dist = float(np.hypot(gx - sx, gy - sy))
        max_dist = max(1.0, float(min(w, h) * 0.30))
        prox_score = max(0.0, 1.0 - dist / max_dist)
        if prox_score > best_score:
            best_score = prox_score
            best = (gx, gy, round(0.50 + 0.35 * prox_score, 3))

    return best


def _extract_patch(gray: np.ndarray, cx: float, cy: float, half: int) -> np.ndarray | None:
    h, w = gray.shape[:2]
    x0 = int(round(cx)) - half
    y0 = int(round(cy)) - half
    x1 = x0 + 2 * half
    y1 = y0 + 2 * half
    if x0 < 0 or y0 < 0 or x1 > w or y1 > h:
        return None
    patch = gray[y0:y1, x0:x1]
    if patch.shape != (2 * half, 2 * half):
        return None
    return patch


def track_barbell(
    frames: list[tuple[int, float, np.ndarray]],
    pose_frames: list[dict[str, Any]],
    user_seed: dict[str, float] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """
    Track the barbell end/plate center across video frames.
    Uses normalized cross-correlation template matching anchored on the frame-0 patch
    (user_seed if provided, else auto-detected circle near shoulder).

    Unlike naive single-point optical flow:
      - Uses a generous patch around the bar end/collar so flat metal centers still lock.
      - Never permanently aborts on a single blurry frame; re-searches near last-known/shoulder.
      - Clearly labels fallback frames as `estimated_shoulder_proxy` when confidence drops.
    """
    if not frames:
        return [], {"mode": "none", "init_confidence": 0.0, "tracked_ratio": 0.0, "warning": None}

    h, w = frames[0][2].shape[:2]
    min_dim = min(w, h)
    half = max(16, min(48, int(min_dim * 0.045)))
    search_r = max(half + 24, int(min_dim * 0.12))

    first_shoulder = None
    for pf in pose_frames:
        if pf.get("landmarks") and pf["landmarks"].get("shoulder"):
            first_shoulder = pf["landmarks"]["shoulder"]
            break

    init_mode = "shoulder_proxy_fallback"
    init_conf = 0.0
    cur_pt: np.ndarray | None = None

    if (
        user_seed is not None
        and 0.0 <= user_seed.get("x", -1) <= 1.0
        and 0.0 <= user_seed.get("y", -1) <= 1.0
    ):
        cur_pt = np.array([user_seed["x"] * w, user_seed["y"] * h], dtype=np.float32)
        init_mode = "user_seeded"
        init_conf = 0.92
    else:
        det = _auto_detect_bar_center(frames[0][2], first_shoulder)
        if det is not None:
            cur_pt = np.array([det[0], det[1]], dtype=np.float32)
            init_mode = "auto_circle_detected"
            init_conf = det[2]

    first_gray = cv2.cvtColor(frames[0][2], cv2.COLOR_BGR2GRAY)
    template: np.ndarray | None = None
    if cur_pt is not None:
        # Clamp seed slightly inward so patch fits inside frame bounds
        cx = float(np.clip(cur_pt[0], half, w - half - 1))
        cy = float(np.clip(cur_pt[1], half, h - half - 1))
        cur_pt = np.array([cx, cy], dtype=np.float32)
        template = _extract_patch(first_gray, cx, cy, half)

    # Track offset from shoulder when visible so if brief blur occurs we can re-center search
    bar_shoulder_offset: np.ndarray | None = None
    if cur_pt is not None and first_shoulder is not None:
        sh_px = np.array([first_shoulder["x"] * w, first_shoulder["y"] * h], dtype=np.float32)
        bar_shoulder_offset = cur_pt - sh_px

    bar_points: list[dict[str, Any]] = []
    tracked_frames = 0
    proxy_frames = 0
    match_threshold = 0.45

    for i, (frame_idx, ts, bgr) in enumerate(frames):
        pf = pose_frames[i] if i < len(pose_frames) else {}
        shoulder = pf.get("landmarks", {}).get("shoulder") if pf.get("landmarks") else None

        if i == 0 and cur_pt is not None and template is not None:
            bar_points.append(
                {
                    "frame_idx": frame_idx,
                    "timestamp": ts,
                    "x": round(float(cur_pt[0] / w), 5),
                    "y": round(float(cur_pt[1] / h), 5),
                    "confidence": round(init_conf, 3),
                    "source": init_mode,
                }
            )
            tracked_frames += 1
            continue

        if template is not None and cur_pt is not None:
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            # Search center: use shoulder + initial offset if last frame missed, else last point
            search_cx, search_cy = float(cur_pt[0]), float(cur_pt[1])
            if shoulder is not None and bar_shoulder_offset is not None:
                pred = np.array([shoulder["x"] * w, shoulder["y"] * h], dtype=np.float32) + bar_shoulder_offset
                if float(np.hypot(pred[0] - search_cx, pred[1] - search_cy)) > search_r * 0.7:
                    search_cx, search_cy = float(pred[0]), float(pred[1])

            sx0 = max(0, int(round(search_cx)) - search_r)
            sy0 = max(0, int(round(search_cy)) - search_r)
            sx1 = min(w, int(round(search_cx)) + search_r)
            sy1 = min(h, int(round(search_cy)) + search_r)
            roi = gray[sy0:sy1, sx0:sx1]

            if roi.shape[0] >= template.shape[0] and roi.shape[1] >= template.shape[1]:
                res = cv2.matchTemplate(roi, template, cv2.TM_CCOEFF_NORMED)
                _min_v, max_v, _min_l, max_l = cv2.minMaxLoc(res)
                if max_v >= match_threshold:
                    cand_x = float(sx0 + max_l[0] + half)
                    cand_y = float(sy0 + max_l[1] + half)

                    # Gentle sanity check vs shoulder distance
                    ok_dist = True
                    if shoulder is not None:
                        sh_dist = float(
                            np.hypot(cand_x - shoulder["x"] * w, cand_y - shoulder["y"] * h)
                        )
                        if sh_dist > min_dim * 0.45:
                            ok_dist = False

                    if ok_dist:
                        cur_pt = np.array([cand_x, cand_y], dtype=np.float32)
                        tracked_frames += 1
                        bar_points.append(
                            {
                                "frame_idx": frame_idx,
                                "timestamp": ts,
                                "x": round(float(cand_x / w), 5),
                                "y": round(float(cand_y / h), 5),
                                "confidence": round(float(min(0.95, max_v)), 3),
                                "source": f"{init_mode}_template_match",
                            }
                        )
                        continue

        # Fallback for this single frame (does NOT abort tracking for subsequent frames)
        proxy_frames += 1
        if shoulder is not None:
            bar_points.append(
                {
                    "frame_idx": frame_idx,
                    "timestamp": ts,
                    "x": shoulder["x"],
                    "y": shoulder["y"],
                    "confidence": round(min(0.45, shoulder["visibility"] * 0.5), 3),
                    "source": "estimated_shoulder_proxy",
                }
            )
        else:
            bar_points.append(
                {
                    "frame_idx": frame_idx,
                    "timestamp": ts,
                    "x": None,
                    "y": None,
                    "confidence": 0.0,
                    "source": "lost",
                }
            )

    total = max(1, len(frames))
    tracked_ratio = round(tracked_frames / total, 3)
    summary = {
        "mode": init_mode,
        "init_confidence": round(init_conf, 3),
        "tracked_frames": tracked_frames,
        "proxy_fallback_frames": proxy_frames,
        "tracked_ratio": tracked_ratio,
        "warning": (
            "Barbell plate could not be locked cleanly with OpenCV; using shoulder position "
            "as an estimated proxy where lost. Click the barbell end on frame 0 to re-seed."
            if tracked_ratio < 0.7
            else None
        ),
    }
    return bar_points, summary
