from __future__ import annotations

import urllib.request
from pathlib import Path
from typing import Any, Iterable

import cv2
import numpy as np

try:
    import mediapipe as mp  # type: ignore
except ImportError:
    mp = None

try:
    from mediapipe.tasks import python as mp_python  # type: ignore
    from mediapipe.tasks.python import vision as mp_vision  # type: ignore
except Exception:
    mp_python = None
    mp_vision = None

from app.common.errors import PoseDependencyError
from app.config.settings import POSE_MODEL_PATH

POSE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_full/float16/latest/pose_landmarker_full.task"
)


# Shoulder spread / torso length. About 0 side-on, about 0.7 facing the camera (app setting).
MAX_SIDE_VIEW_SHOULDER_SPREAD = 0.40


# MediaPipe Pose landmark indices (same 33-point topology in Tasks & legacy Solutions)
MP_IDX = {
    "nose": 0,
    "left_ear": 7,
    "right_ear": 8,
    "left_shoulder": 11,
    "right_shoulder": 12,
    "left_elbow": 13,
    "right_elbow": 14,
    "left_wrist": 15,
    "right_wrist": 16,
    "left_hip": 23,
    "right_hip": 24,
    "left_knee": 25,
    "right_knee": 26,
    "left_ankle": 27,
    "right_ankle": 28,
    "left_heel": 29,
    "right_heel": 30,
    "left_foot_index": 31,
    "right_foot_index": 32,
}


def has_tasks_api() -> bool:
    return (
        mp is not None
        and mp_python is not None
        and mp_vision is not None
        and hasattr(mp_vision, "PoseLandmarker")
    )


def has_legacy_solutions_api() -> bool:
    return mp is not None and hasattr(mp, "solutions") and hasattr(mp.solutions, "pose")


def is_mediapipe_available() -> bool:
    return has_tasks_api() or has_legacy_solutions_api()


def _ensure_pose_model(model_path: Path = POSE_MODEL_PATH) -> Path:
    if model_path.exists() and model_path.stat().st_size > 100_000:
        return model_path
    model_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        urllib.request.urlretrieve(POSE_MODEL_URL, str(model_path))
    except Exception as exc:
        if model_path.exists():
            model_path.unlink(missing_ok=True)
        raise PoseDependencyError(
            f"Could not download MediaPipe PoseLandmarker model from {POSE_MODEL_URL}: {exc}. "
            f"Download it manually to {model_path}."
        ) from exc
    return model_path


def _pt(lm: Any, source: str = "observed_pose") -> dict[str, Any]:
    vis = getattr(lm, "visibility", None)
    if vis is None:
        vis = getattr(lm, "presence", 1.0)
    if vis is None:
        vis = 1.0
    if not (0.0 <= lm.x <= 1.0 and 0.0 <= lm.y <= 1.0):
        vis = 0.0  # the model guessed a point outside the picture
    return {
        "x": round(float(lm.x), 5),
        "y": round(float(lm.y), 5),
        "visibility": round(float(vis), 4),
        "source": source,
    }


def _choose_facing_side(raw_frames: list[dict[str, Any]]) -> str:
    """Pick the camera-facing side ('left' or 'right') with higher average visibility."""
    left_scores: list[float] = []
    right_scores: list[float] = []
    for fr in raw_frames:
        lms = fr.get("all_landmarks")
        if not lms:
            continue
        for key in ("shoulder", "hip", "knee", "ankle", "heel", "foot_index"):
            left_scores.append(lms[f"left_{key}"]["visibility"])
            right_scores.append(lms[f"right_{key}"]["visibility"])
    if not left_scores and not right_scores:
        return "right"
    return "left" if float(np.mean(left_scores)) >= float(np.mean(right_scores)) else "right"


def _derive_proxies(
    side_pts: dict[str, dict[str, Any]], aspect_ratio: float
) -> dict[str, dict[str, Any]]:
    """Compute estimated anatomical proxies distinct from observed joint centers."""
    hip = side_pts["hip"]
    knee = side_pts["knee"]
    heel = side_pts["heel"]
    toe = side_pts["foot_index"]

    # Midfoot: halfway between heel and toe of the sole (Figure 2-5 / 2-6)
    midfoot = {
        "x": round((heel["x"] + toe["x"]) / 2.0, 5),
        "y": round((heel["y"] + toe["y"]) / 2.0, 5),
        "visibility": round(min(heel["visibility"], toe["visibility"]), 4),
        "source": "estimated_proxy",
    }

    # The document judges depth by the crease of the shorts and the top of the kneecap, but the
    # pose model gives joint centres. These offsets (fractions of thigh length) were set by eye
    # from bottom-position frames of three test clips; the depth rule's margin covers their error.
    thigh_dx = abs(hip["x"] - knee["x"]) * aspect_ratio
    thigh = float(np.hypot(thigh_dx, hip["y"] - knee["y"])) or 1e-6
    bent = thigh_dx / thigh  # 0 standing, 1 when the thigh is level
    hip_crease_proxy = {
        "x": hip["x"],
        "y": round(hip["y"] - 0.10 * bent * thigh, 5),
        "visibility": hip["visibility"],
        "source": "estimated_proxy",
    }
    patella_top_proxy = {
        "x": knee["x"],
        "y": round(knee["y"] - (0.10 + 0.15 * bent) * thigh, 5),
        "visibility": knee["visibility"],
        "source": "estimated_proxy",
    }

    return {
        "midfoot_proxy": midfoot,
        "hip_crease_proxy": hip_crease_proxy,
        "patella_top_proxy": patella_top_proxy,
    }


def _extract_with_tasks_api(
    frames: Iterable[tuple[int, float, np.ndarray]],
    min_detection_confidence: float,
    min_tracking_confidence: float,
) -> tuple[list[dict[str, Any]], int]:
    model_path = _ensure_pose_model()
    options = mp_vision.PoseLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(model_path)),
        running_mode=mp_vision.RunningMode.VIDEO,
        num_poses=1,
        min_pose_detection_confidence=min_detection_confidence,
        min_pose_presence_confidence=min_detection_confidence,
        min_tracking_confidence=min_tracking_confidence,
    )

    raw_frames: list[dict[str, Any]] = []
    detected_count = 0
    last_ts_ms = -1

    with mp_vision.PoseLandmarker.create_from_options(options) as landmarker:
        for frame_idx, ts, bgr in frames:
            rgb = np.ascontiguousarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            ts_ms = max(last_ts_ms + 1, int(round(ts * 1000)))
            last_ts_ms = ts_ms

            result = landmarker.detect_for_video(mp_image, ts_ms)
            if not result.pose_landmarks:
                raw_frames.append(
                    {
                        "frame_idx": frame_idx,
                        "timestamp": ts,
                        "detected": False,
                        "all_landmarks": None,
                    }
                )
                continue

            detected_count += 1
            lms = result.pose_landmarks[0]
            named = {name: _pt(lms[idx], "observed_pose") for name, idx in MP_IDX.items()}
            raw_frames.append(
                {
                    "frame_idx": frame_idx,
                    "timestamp": ts,
                    "detected": True,
                    "all_landmarks": named,
                }
            )

    return raw_frames, detected_count


def _extract_with_legacy_solutions(
    frames: Iterable[tuple[int, float, np.ndarray]],
    model_complexity: int,
    min_detection_confidence: float,
    min_tracking_confidence: float,
) -> tuple[list[dict[str, Any]], int]:
    mp_pose = mp.solutions.pose
    raw_frames: list[dict[str, Any]] = []
    detected_count = 0

    with mp_pose.Pose(
        static_image_mode=False,
        model_complexity=model_complexity,
        smooth_landmarks=True,
        enable_segmentation=False,
        min_detection_confidence=min_detection_confidence,
        min_tracking_confidence=min_tracking_confidence,
    ) as pose:
        for frame_idx, ts, bgr in frames:
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            result = pose.process(rgb)
            if not result.pose_landmarks:
                raw_frames.append(
                    {
                        "frame_idx": frame_idx,
                        "timestamp": ts,
                        "detected": False,
                        "all_landmarks": None,
                    }
                )
                continue

            detected_count += 1
            lms = result.pose_landmarks.landmark
            named = {name: _pt(lms[idx], "observed_pose") for name, idx in MP_IDX.items()}
            raw_frames.append(
                {
                    "frame_idx": frame_idx,
                    "timestamp": ts,
                    "detected": True,
                    "all_landmarks": named,
                }
            )

    return raw_frames, detected_count


def extract_pose_sequence(
    frames: Iterable[tuple[int, float, np.ndarray]],
    aspect_ratio: float,
    model_complexity: int = 1,
    min_detection_confidence: float = 0.5,
    min_tracking_confidence: float = 0.5,
) -> tuple[str, list[dict[str, Any]], dict[str, Any]]:
    """
    Run MediaPipe Pose over decoded video frames.
    Supports both MediaPipe Tasks API (0.10.20+ / 1.x) and legacy mp.solutions.pose.
    Returns (facing_side, pose_frames, framing_stats).
    """
    if has_tasks_api():
        raw_frames, detected_count = _extract_with_tasks_api(
            frames, min_detection_confidence, min_tracking_confidence
        )
    elif has_legacy_solutions_api():
        raw_frames, detected_count = _extract_with_legacy_solutions(
            frames, model_complexity, min_detection_confidence, min_tracking_confidence
        )
    else:
        raise PoseDependencyError(
            "MediaPipe Pose is not installed in this Python environment. "
            "Run `pip install -r backend/requirements.txt` inside your virtual environment."
        )

    facing_side = _choose_facing_side(raw_frames)
    opposite = "right" if facing_side == "left" else "left"

    pose_frames: list[dict[str, Any]] = []
    shoulder_width_ratios: list[float] = []
    feet_out_of_frame_frames = 0
    head_out_of_frame_frames = 0

    for fr in raw_frames:
        all_lms = fr.pop("all_landmarks")
        if not all_lms:
            fr["landmarks"] = None
            fr["proxies"] = None
            fr["in_frame"] = False
            pose_frames.append(fr)
            continue

        side_pts = {
            "nose": all_lms["nose"],
            "ear": all_lms[f"{facing_side}_ear"],
            "shoulder": all_lms[f"{facing_side}_shoulder"],
            "elbow": all_lms[f"{facing_side}_elbow"],
            "wrist": all_lms[f"{facing_side}_wrist"],
            "hip": all_lms[f"{facing_side}_hip"],
            "knee": all_lms[f"{facing_side}_knee"],
            "ankle": all_lms[f"{facing_side}_ankle"],
            "heel": all_lms[f"{facing_side}_heel"],
            "foot_index": all_lms[f"{facing_side}_foot_index"],
        }

        sh_l = all_lms["left_shoulder"]
        sh_r = all_lms["right_shoulder"]
        sh_spread = abs(sh_l["x"] - sh_r["x"]) * aspect_ratio
        torso_len = float(
            np.hypot(
                (all_lms[f"{facing_side}_shoulder"]["x"] - all_lms[f"{facing_side}_hip"]["x"])
                * aspect_ratio,
                all_lms[f"{facing_side}_shoulder"]["y"] - all_lms[f"{facing_side}_hip"]["y"],
            )
        )
        if torso_len > 0.05:
            shoulder_width_ratios.append(sh_spread / torso_len)

        heel_y = side_pts["heel"]["y"]
        toe_y = side_pts["foot_index"]["y"]
        if heel_y > 0.99 or toe_y > 0.99 or side_pts["ankle"]["visibility"] < 0.35:
            feet_out_of_frame_frames += 1

        if side_pts["nose"]["y"] < 0.01 or side_pts["shoulder"]["y"] < 0.01:
            head_out_of_frame_frames += 1

        proxies = _derive_proxies(side_pts, aspect_ratio)
        fr["landmarks"] = side_pts
        fr["proxies"] = proxies
        fr["far_side_hip_vis"] = all_lms[f"{opposite}_hip"]["visibility"]
        fr["in_frame"] = True
        pose_frames.append(fr)

    total = max(1, len(raw_frames))
    mean_sh_ratio = float(np.mean(shoulder_width_ratios)) if shoulder_width_ratios else 0.0
    framing_stats = {
        "total_frames": len(raw_frames),
        "detected_frames": detected_count,
        "detection_rate": round(detected_count / total, 3),
        "facing_side": facing_side,
        "feet_out_of_frame_ratio": round(feet_out_of_frame_frames / total, 3),
        "head_out_of_frame_ratio": round(head_out_of_frame_frames / total, 3),
        "mean_shoulder_spread_to_torso_ratio": round(mean_sh_ratio, 3),
        "likely_non_side_view": mean_sh_ratio > MAX_SIDE_VIEW_SHOULDER_SPREAD,
    }
    return facing_side, pose_frames, framing_stats
