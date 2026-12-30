"""Turns tracked points into repetitions and measurements.

All geometry uses "height units": y is a fraction of picture height and x is scaled by the aspect
ratio, so distances and angles are correct for portrait and landscape video. Screen y grows
downwards, so a larger y is lower in the picture.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from app.modules.analysis.pose_tracker import is_side_view

LANDMARKS = ("nose", "ear", "shoulder", "elbow", "wrist", "hip", "knee", "ankle", "heel", "foot_index")
MIN_SQUAT_TRAVEL = 0.20  # hip travel / leg length below which there is no squat (app setting)
# Hip-to-ankle height / torso length when upright. Test clips: 1.4-1.7 standing, 0.5 at most sitting
# at a table, where the pose model guesses the legs (app setting).
MIN_STANDING_HEIGHT = 0.9
EARLY_ASCENT_SEC = 0.35
MIN_ANGLE_ERROR_DEG = 5.0


def mark_hidden_landmarks(
    pose_frames: list[dict[str, Any]], bar_points: list[dict[str, Any]], aspect_ratio: float
) -> None:
    """
    The near-side plate is closer to the camera than the lifter, so any landmark inside its
    outline is a guess by the pose model, whatever visibility the model reports.
    """
    for frame, bar in zip(pose_frames, bar_points):
        if not frame.get("landmarks") or bar["x"] is None or not bar["radius"]:
            continue
        landmarks = frame["landmarks"]
        for lm in landmarks.values():
            gap = math.hypot((lm["x"] - bar["x"]) * aspect_ratio, lm["y"] - bar["y"])
            if gap < bar["radius"]:
                lm["source"] = "estimated_hidden"
        # Without a visible knee, the pose model also misplaces the lower leg and foot.
        if landmarks["knee"]["source"] == "estimated_hidden":
            for name in ("ankle", "heel", "foot_index"):
                landmarks[name]["source"] = "estimated_hidden"


def _smooth(values: np.ndarray, median: int, mean: int) -> np.ndarray:
    """Centred smoothing: removes jitter without shifting the curve in time."""

    def windows(v: np.ndarray, size: int) -> np.ndarray:
        padded = np.pad(v, size // 2, mode="edge")
        return np.lib.stride_tricks.sliding_window_view(padded, size)

    return windows(np.median(windows(values, median), axis=1), mean).mean(axis=1)


class _Motion:
    """Gap-filled, lightly smoothed position of every point through the clip."""

    def __init__(
        self,
        pose_frames: list[dict[str, Any]],
        bar_points: list[dict[str, Any]],
        aspect_ratio: float,
    ):
        self.frames = pose_frames
        self.times = np.array([f["timestamp"] for f in pose_frames])
        self.fps = 1.0 / float(np.median(np.diff(self.times)))
        known = [i for i, f in enumerate(pose_frames) if f.get("landmarks")]

        def track(group: str, name: str) -> np.ndarray:
            pts = np.array(
                [
                    [pose_frames[i][group][name]["x"] * aspect_ratio, pose_frames[i][group][name]["y"]]
                    for i in known
                ]
            )
            filled = [np.interp(range(len(pose_frames)), known, pts[:, k]) for k in (0, 1)]
            return np.stack([_smooth(axis, 3, 3) for axis in filled], axis=1)

        self.pt = {name: track("landmarks", name) for name in LANDMARKS}
        self.crease = track("proxies", "hip_crease_proxy")
        self.patella = track("proxies", "patella_top_proxy")
        self.bar = np.array(
            [[b["x"] * aspect_ratio, b["y"]] if b["x"] is not None else [np.nan, np.nan] for b in bar_points]
        )
        self.bar_measured = np.array([b["source"].startswith("tracked") for b in bar_points])

        # The feet stay planted, so they are the reference that cancels hand-held camera movement.
        foot = (self.pt["heel"] + self.pt["foot_index"]) / 2
        self.midfoot = np.stack([_smooth(foot[:, k], 9, 5) for k in (0, 1)], axis=1)
        self.hip_drop = self.pt["hip"][:, 1] - self.midfoot[:, 1]

        self.foot_len = float(np.median(np.linalg.norm(self.pt["foot_index"] - self.pt["heel"], axis=1)))
        self.thigh_len = float(np.percentile(np.linalg.norm(self.pt["hip"] - self.pt["knee"], axis=1), 90))
        self.leg_len = float(np.percentile(np.linalg.norm(self.pt["hip"] - self.pt["ankle"], axis=1), 90))
        ahead = np.median(self.pt["foot_index"][:, 0] - self.pt["heel"][:, 0])
        self.forward = 1.0 if ahead >= 0 else -1.0

    def visibility(self, i: int, name: str) -> float:
        lms = self.frames[i].get("landmarks")
        return lms[name]["visibility"] if lms else 0.0

    def hidden(self, i: int, name: str) -> bool:
        lms = self.frames[i].get("landmarks")
        return not lms or lms[name]["source"] == "estimated_hidden"

    def stands_up(self, begin: int, end: int) -> bool:
        """True if the lifter is upright at some point, which rules out someone who is just sitting."""
        span = slice(begin, end + 1)
        legs = self.pt["ankle"][span, 1] - self.pt["hip"][span, 1]
        torso = np.linalg.norm(self.pt["shoulder"][span] - self.pt["hip"][span], axis=1)
        return float(legs.max()) >= MIN_STANDING_HEIGHT * float(np.median(torso))

    def back_angle(self, i: int) -> tuple[float, float]:
        """
        Torso angle from the floor and its likely error, in degrees. When the plate covers the
        shoulder, the hip-to-shoulder and hip-to-bar lines are averaged and their disagreement
        widens the error.
        """
        by_shoulder = _floor_angle(self.pt["hip"][i], self.pt["shoulder"][i])
        if not self.hidden(i, "shoulder") or np.isnan(self.bar[i, 0]):
            return by_shoulder, MIN_ANGLE_ERROR_DEG
        by_bar = _floor_angle(self.pt["hip"][i], self.bar[i])
        return (by_shoulder + by_bar) / 2, max(MIN_ANGLE_ERROR_DEG, abs(by_shoulder - by_bar) / 2)


def _floor_angle(low: np.ndarray, high: np.ndarray) -> float:
    return math.degrees(math.atan2(abs(low[1] - high[1]), abs(high[0] - low[0])))


def _joint_angle(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
    u, v = a - b, c - b
    cos = float(np.dot(u, v) / max(1e-9, np.linalg.norm(u) * np.linalg.norm(v)))
    return math.degrees(math.acos(max(-1.0, min(1.0, cos))))


def segment_reps(hip_drop: np.ndarray, fps: float, leg_len: float) -> list[tuple[int, int, int]]:
    """Return (start, bottom, end) frame positions of each repetition from hip height."""
    standing, deepest = np.percentile(hip_drop, 15), np.percentile(hip_drop, 98)
    travel = float(deepest - standing)
    if travel < MIN_SQUAT_TRAVEL * leg_len:
        return []
    moving, deep = standing + 0.20 * travel, standing + 0.55 * travel
    lead = int(0.25 * fps)
    min_frames = max(5, int(0.8 * fps))

    reps: list[tuple[int, int, int]] = []
    start: int | None = None
    for i in range(len(hip_drop) + 1):
        ended = i == len(hip_drop)
        if not ended and hip_drop[i] > moving:
            start = i if start is None else start
            continue
        if start is None:
            continue
        begin, end = max(0, start - lead), min(len(hip_drop) - 1, i)
        bottom = begin + int(np.argmax(hip_drop[begin : end + 1]))
        came_up = hip_drop[bottom] - hip_drop[end] > 0.4 * travel  # clip may stop mid-rep
        if hip_drop[bottom] >= deep and came_up and end - begin >= min_frames:
            reps.append((begin, bottom, end))
        start = None
    return reps


def _rep_metrics(m: _Motion, begin: int, bottom: int, end: int) -> dict[str, Any]:
    pt = m.pt
    early = min(end, bottom + max(2, round(EARLY_ASCENT_SEC * m.fps)))
    angle, angle_error = m.back_angle(bottom)
    early_angle, early_error = m.back_angle(early)

    # Time spent within 5% of the lowest position, counted outwards from the bottom.
    span = m.hip_drop[begin : end + 1]
    near = m.hip_drop[bottom] - 0.05 * float(np.ptp(span))
    first = last = bottom
    while first > begin and m.hip_drop[first - 1] >= near:
        first -= 1
    while last < end and m.hip_drop[last + 1] >= near:
        last += 1

    # Heel height relative to the toe, so camera shake does not look like a heel lift.
    lift = (pt["foot_index"][:, 1] - pt["heel"][:, 1])[begin : end + 1]
    heel_rise = float(np.percentile(lift, 90) - np.median(lift[: max(3, int(0.3 * m.fps))]))

    rep_bar = m.bar[begin : end + 1]
    offset = (rep_bar[:, 0] - m.midfoot[begin : end + 1, 0]) * m.forward / m.foot_len
    offset = offset[~np.isnan(offset)]
    bar_ok = len(offset) >= 5

    ear, nose = pt["ear"][bottom], pt["nose"][bottom]
    head_hidden = m.hidden(bottom, "ear") or m.hidden(bottom, "nose")
    foot_hidden = m.hidden(bottom, "heel") or m.hidden(bottom, "foot_index")
    leg_hidden = m.hidden(bottom, "hip") or m.hidden(bottom, "knee")

    def seen(*names: str) -> float:
        return round(min(m.visibility(bottom, n) for n in names), 3)

    values = {
        "depth_below_knee_ratio": (m.crease[bottom, 1] - m.patella[bottom, 1]) / m.thigh_len,
        "bottom_back_angle_deg": angle,
        "bottom_back_angle_error_deg": angle_error,
        "early_ascent_back_angle_change_deg": early_angle - angle,
        "early_ascent_back_angle_error_deg": max(angle_error, early_error),
        "bottom_knee_angle_deg": _joint_angle(pt["hip"][bottom], pt["knee"][bottom], pt["ankle"][bottom]),
        "bottom_hip_angle_deg": _joint_angle(pt["shoulder"][bottom], pt["hip"][bottom], pt["knee"][bottom]),
        "bar_horizontal_range_ratio": float(np.ptp(np.percentile(offset, [3, 97]))) if bar_ok else None,
        "bar_mean_offset_from_midfoot_ratio": float(np.mean(offset)) if bar_ok else None,
        "bar_measured_share": float(np.mean(m.bar_measured[begin : end + 1])),
        "bottom_pause_sec": float(m.times[last] - m.times[first]),
        "head_pitch_deg": math.degrees(math.atan2(ear[1] - nose[1], abs(nose[0] - ear[0]) + 1e-6)),
        "heel_rise_ratio": max(0.0, heel_rise / m.foot_len),
        "knee_past_toe_ratio": (pt["knee"][bottom, 0] - pt["foot_index"][bottom, 0])
        * m.forward
        / m.foot_len,
        "leg_visibility": 0.0 if leg_hidden else seen("hip", "knee"),
        "torso_visibility": seen("hip", "shoulder"),
        "head_visibility": 0.0 if head_hidden else seen("ear", "nose"),
        "foot_visibility": 0.0 if foot_hidden else seen("heel", "foot_index"),
    }
    return {k: None if v is None else round(float(v), 3) for k, v in values.items()}


def analyze_kinematics(
    pose_frames: list[dict[str, Any]], bar_points: list[dict[str, Any]], aspect_ratio: float
) -> list[dict[str, Any]]:
    """Find and measure the repetitions in one shot. Returns [] when no complete squat is visible."""
    if sum(1 for f in pose_frames if f.get("landmarks")) < 8:
        return []
    motion = _Motion(pose_frames, bar_points, aspect_ratio)
    reps = []
    for begin, bottom, end in segment_reps(motion.hip_drop, motion.fps, motion.leg_len):
        if not motion.stands_up(begin, end):
            continue
        start_f, bottom_f, end_f = (pose_frames[i] for i in (begin, bottom, end))
        rep_frames = pose_frames[begin : end + 1]
        seen = sum(1 for f in rep_frames if f["landmarks"])
        warnings = []
        if motion.hidden(bottom, "shoulder"):
            warnings.append("The plate covers the shoulder at the bottom, so back angle is an estimate.")
        if motion.hidden(bottom, "ear") or motion.hidden(bottom, "nose"):
            warnings.append("The plate covers the head at the bottom, so gaze cannot be judged.")
        reps.append(
            {
                "rep_number": len(reps) + 1,
                "start_time": start_f["timestamp"],
                "bottom_time": bottom_f["timestamp"],
                "end_time": end_f["timestamp"],
                "bottom_frame": bottom_f["frame_idx"],
                "pose_found_at_bottom": bool(bottom_f.get("landmarks")),
                "side_view": is_side_view(rep_frames),
                "detection_rate": round(seen / len(rep_frames), 3),
                "metrics": _rep_metrics(motion, begin, bottom, end),
                "warnings": warnings,
            }
        )
    return reps
