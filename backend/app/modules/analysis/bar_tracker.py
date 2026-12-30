"""Barbell tracking.

The weight plate is the only part of a barbell that is reliably visible from the side, so we
look for a plate-sized circle in every frame and link the detections into one path. A path is
accepted only if it moves up and down with the lifter; otherwise we report that no barbell was
found rather than following whatever happens to be near the shoulder.
"""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from app.modules.analysis.pose_tracker import is_side_view

# Engineering settings (not document rules). Sizes are fractions of the lifter's visible height.
MIN_PLATE_RADIUS = 0.095
MAX_PLATE_RADIUS = 0.24
MAX_SHOULDER_DISTANCE = 0.40
MIN_EDGE_SUPPORT = 0.38
MIN_PATH_SUPPORT = 0.70  # side-view test clips: real plates 0.83-0.89, false circles 0.45-0.58
MIN_TRACK_COVERAGE = 0.50
MAX_GAP_FRAMES = 6
TEMPLATE_THRESHOLD = 0.60

_ANGLES = np.linspace(0, 2 * np.pi, 96, endpoint=False)
_COS, _SIN = np.cos(_ANGLES), np.sin(_ANGLES)


def _interp(values: list[float | None]) -> np.ndarray | None:
    known = [i for i, v in enumerate(values) if v is not None]
    if len(known) < 5:
        return None
    return np.interp(range(len(values)), known, [values[i] for i in known])


def _body_reference(pose_frames: list[dict[str, Any]], w: int, h: int) -> dict[str, Any] | None:
    """Lifter height, plus shoulder and hip position for every frame, in pixels."""

    def series(name: str, axis: str, scale: int) -> np.ndarray | None:
        return _interp(
            [f["landmarks"][name][axis] * scale if f.get("landmarks") else None for f in pose_frames]
        )

    sx, sy = series("shoulder", "x", w), series("shoulder", "y", h)
    hy, ear_y, ankle_y = series("hip", "y", h), series("ear", "y", h), series("ankle", "y", h)
    if any(s is None for s in (sx, sy, hy, ear_y, ankle_y)):
        return None
    height = float(np.percentile(ankle_y - ear_y, 90))
    if height < 40:
        return None
    return {"sx": sx, "sy": sy, "hy": hy, "height": height}


def _edge_support(gx: np.ndarray, gy: np.ndarray, cx: float, cy: float, r: float) -> float:
    """Share of the circle outline that has a real edge running along it (0-1)."""
    h, w = gx.shape
    best = np.zeros(len(_ANGLES))
    inside = np.zeros(len(_ANGLES), dtype=bool)
    for scale in (0.95, 0.975, 1.0, 1.025, 1.05):
        xs = np.round(cx + r * scale * _COS).astype(int)
        ys = np.round(cy + r * scale * _SIN).astype(int)
        ok = (xs >= 0) & (xs < w) & (ys >= 0) & (ys < h)
        dx, dy = gx[ys[ok], xs[ok]], gy[ys[ok], xs[ok]]
        mag = np.hypot(dx, dy)
        radial = np.abs(dx * _COS[ok] + dy * _SIN[ok])
        good = (mag > 45) & (radial > 0.8 * mag)
        best[ok] = np.maximum(best[ok], good)
        inside |= ok
    if inside.mean() < 0.6:
        return 0.0
    return float(best[inside].mean())


def _plate_candidates(
    gray: np.ndarray, shoulder: tuple[float, float], height: float
) -> list[tuple[float, float, float, float]]:
    """Plate-sized circles near the upper body as (x, y, radius, edge support)."""
    h, w = gray.shape
    reach = int(height * (MAX_SHOULDER_DISTANCE + MAX_PLATE_RADIUS))
    x0, x1 = max(0, int(shoulder[0]) - reach), min(w, int(shoulder[0]) + reach)
    y0, y1 = max(0, int(shoulder[1]) - reach), min(h, int(shoulder[1]) + reach)
    if x1 - x0 < 40 or y1 - y0 < 40:
        return []
    roi = cv2.GaussianBlur(gray[y0:y1, x0:x1], (5, 5), 1.2)
    circles = cv2.HoughCircles(
        roi,
        cv2.HOUGH_GRADIENT,
        dp=1.5,
        minDist=max(4, int(height * 0.02)),
        param1=90,
        param2=22,
        minRadius=int(height * MIN_PLATE_RADIUS),
        maxRadius=int(height * MAX_PLATE_RADIUS),
    )
    if circles is None:
        return []
    gx = cv2.Sobel(roi, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(roi, cv2.CV_32F, 0, 1, ksize=3)
    found = []
    for cx, cy, r in circles.reshape(-1, 3)[:40]:
        dist = np.hypot(cx + x0 - shoulder[0], cy + y0 - shoulder[1])
        if dist > height * MAX_SHOULDER_DISTANCE:
            continue
        support = _edge_support(gx, gy, float(cx), float(cy), float(r))
        if support >= MIN_EDGE_SUPPORT:
            found.append((float(cx + x0), float(cy + y0), float(r), support))
    found.sort(key=lambda c: -c[3])
    return found[:12]


def _link_path(
    candidates: list[list[tuple[float, float, float, float]]], hip_y: np.ndarray, height: float
) -> dict[int, tuple[float, float, float, float]]:
    """
    Best-scoring chain of detections (dynamic programming). Steps are judged relative to the
    hip's own movement, so a static circle in the background scores worse than the plate.
    """
    nodes = [(i, c) for i, frame in enumerate(candidates) for c in frame]
    if not nodes:
        return {}
    score = np.array([c[3] for _, c in nodes])
    parent = [-1] * len(nodes)
    by_frame: dict[int, list[int]] = {}
    for n, (i, c) in enumerate(nodes):
        best = 0.0
        for back in range(1, MAX_GAP_FRAMES + 2):
            for p in by_frame.get(i - back, []):
                q = nodes[p][1]
                dx = (c[0] - q[0]) / height
                dy = (c[1] - q[1] - (hip_y[i] - hip_y[i - back])) / height
                step = np.hypot(dx, dy)
                if step > 0.06 * back + 0.03:
                    continue
                resize = abs(np.log(c[2] / q[2]))
                value = score[p] - 6.0 * step - 3.0 * resize - 0.1 * (back - 1)
                if value > best:
                    best, parent[n] = value, p
        score[n] += best
        by_frame.setdefault(i, []).append(n)
    path: dict[int, tuple[float, float, float, float]] = {}
    n = int(np.argmax(score))
    while n >= 0:
        path[nodes[n][0]] = nodes[n][1]
        n = parent[n]
    return path


def _moves_with_lifter(path: dict[int, Any], hip_y: np.ndarray, height: float) -> bool:
    idx = sorted(path)
    ys = np.array([path[i][1] for i in idx])
    hips = hip_y[idx]
    if np.ptp(hips) < 0.06 * height:
        return True  # nobody squatted, so movement cannot be compared
    if np.ptp(ys) < 0.4 * np.ptp(hips):
        return False
    return float(np.corrcoef(ys, hips)[0, 1]) > 0.8


def _follow_click(
    grays: list[np.ndarray], seed: tuple[float, float], hip_y: np.ndarray, height: float
) -> dict[int, tuple[float, float, float, float]]:
    """Follow the image patch the user clicked. Used only when no plate outline is found there."""
    half = max(10, int(height * 0.045))
    h, w = grays[0].shape
    x = float(np.clip(seed[0], half, w - half - 1))
    y = float(np.clip(seed[1], half, h - half - 1))
    template = grays[0][int(y) - half : int(y) + half, int(x) - half : int(x) + half]
    path = {0: (x, y, 0.0, 1.0)}
    last = 0
    for i in range(1, len(grays)):
        px, py = path[last][0], path[last][1] + (hip_y[i] - hip_y[last])
        reach = int(half + height * min(0.12, 0.05 * (i - last)))
        x0, y0 = max(0, int(px) - reach), max(0, int(py) - reach)
        roi = grays[i][y0 : int(py) + reach, x0 : int(px) + reach]
        if roi.shape[0] < 2 * half or roi.shape[1] < 2 * half:
            continue
        _, value, _, loc = cv2.minMaxLoc(cv2.matchTemplate(roi, template, cv2.TM_CCOEFF_NORMED))
        if value >= TEMPLATE_THRESHOLD:
            path[i] = (x0 + loc[0] + half, y0 + loc[1] + half, 0.0, float(value))
            last = i
    return path


def _find_plate_path(
    candidates: list[list[tuple[float, float, float, float]]],
    hip_y: np.ndarray,
    height: float,
    seed: tuple[float, float] | None = None,
) -> dict[int, tuple[float, float, float, float]]:
    """A path that is long, clearly plate-shaped and moves with the lifter, or {}."""
    if seed is not None:
        near = [c for c in candidates[0] if np.hypot(c[0] - seed[0], c[1] - seed[1]) < c[2]]
        candidates = [near, *candidates[1:]]
    path = _link_path(candidates, hip_y, height)
    if (
        len(path) < MIN_TRACK_COVERAGE * len(candidates)
        or np.median([c[3] for c in path.values()]) < MIN_PATH_SUPPORT
        or not _moves_with_lifter(path, hip_y, height)
    ):
        return {}
    if seed is not None:
        x, y, r, _ = path[min(path)]
        if min(path) > MAX_GAP_FRAMES or np.hypot(x - seed[0], y - seed[1]) > 1.3 * r:
            return {}
    return path


def track_barbell(
    grays: list[np.ndarray],
    timeline: list[tuple[int, float]],
    pose_frames: list[dict[str, Any]],
    user_seed: dict[str, float] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """
    Return one bar point per frame and a tracking summary. Point sources:
      tracked_plate / tracked_click  measured in that frame
      interpolated                   short gap between two measured frames (estimate)
      lost                           no position is reported
    """
    total = len(grays)
    path: dict[int, tuple[float, float, float, float]] = {}
    mode = "not_found"
    side_view = is_side_view(pose_frames)
    if side_view:  # a plate only looks round from the side; from the front, the body can pass for one
        h, w = grays[0].shape
        body = _body_reference(pose_frames, w, h)
        if body is not None:
            height, hip_y = body["height"], body["hy"]
            candidates = [
                _plate_candidates(g, (body["sx"][i], body["sy"][i]), height)
                for i, g in enumerate(grays)
            ]
            seed = (user_seed["x"] * w, user_seed["y"] * h) if user_seed else None
            if seed is not None:
                path, mode = _find_plate_path(candidates, hip_y, height, seed), "user_confirmed_plate"
            if not path:
                path, mode = _find_plate_path(candidates, hip_y, height), "plate_detected"
            if not path and seed is not None:
                path, mode = _follow_click(grays, seed, hip_y, height), "user_click_followed"
                if len(path) < MIN_TRACK_COVERAGE * total or not _moves_with_lifter(path, hip_y, height):
                    path = {}
            if not path:
                mode = "not_found"

    source = "tracked_click" if mode == "user_click_followed" else "tracked_plate"
    points: list[dict[str, Any]] = []
    for i, (frame_idx, ts) in enumerate(timeline):
        point = {"frame_idx": frame_idx, "timestamp": ts, "x": None, "y": None, "radius": None}
        if i in path:
            x, y, r, conf = path[i]
            point.update(confidence=round(min(1.0, conf), 3), source=source)
        else:
            before = max((k for k in path if k < i), default=None)
            after = min((k for k in path if k > i), default=None)
            if before is None or after is None or after - before > MAX_GAP_FRAMES + 1:
                points.append({**point, "confidence": 0.0, "source": "lost"})
                continue
            t = (i - before) / (after - before)
            x, y, r = (path[before][k] * (1 - t) + path[after][k] * t for k in range(3))
            point.update(confidence=0.3, source="interpolated")
        point.update(x=round(x / w, 5), y=round(y / h, 5), radius=round(r / h, 5) if r else None)
        points.append(point)

    # Light centred smoothing removes 1-2 px detection jitter without delaying the path.
    raw = [(p["x"], p["y"]) for p in points]
    for i, p in enumerate(points):
        near = [q for q in raw[max(0, i - 1) : i + 2] if q[0] is not None]
        if p["x"] is not None:
            p["x"] = round(float(np.mean([q[0] for q in near])), 5)
            p["y"] = round(float(np.mean([q[1] for q in near])), 5)

    warning = None
    if not side_view:
        warning = "The bar is only tracked when the camera is side-on."
    elif mode == "not_found":
        warning = (
            "The point you clicked could not be followed through the video, so bar path is not assessed."
            if user_seed
            else "No barbell plate was found moving with the lifter, so bar path is not assessed. "
            "If there is a bar, go back and click its end on the first frame."
        )
    elif user_seed and mode == "plate_detected":
        warning = "Your click did not match a weight plate, so the plate we found was used instead."
    elif len(path) < 0.7 * total:
        warning = "The bar was hidden or unclear in part of the video; those moments are left out of the path."
    return points, {
        "mode": mode,
        "bar_found": mode != "not_found",
        "total_frames": total,
        "tracked_frames": len(path),
        "tracked_ratio": round(len(path) / max(1, total), 3),
        "warning": warning,
    }


def combine_summaries(summaries: list[dict[str, Any]]) -> dict[str, Any]:
    """One tracking summary for a video made of several shots."""
    best = max(summaries, key=lambda s: s["tracked_frames"])
    tracked = sum(s["tracked_frames"] for s in summaries)
    total = sum(s["total_frames"] for s in summaries)
    warning = best["warning"]
    if best["bar_found"] and not all(s["bar_found"] for s in summaries):
        warning = "The bar was not found in every shot of this video, so bar path is missing for some reps."
    return {
        **best,
        "total_frames": total,
        "tracked_frames": tracked,
        "tracked_ratio": round(tracked / max(1, total), 3),
        "warning": warning,
    }
