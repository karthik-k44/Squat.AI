"""The critical path: video -> joints -> bar -> reps -> assessment."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Iterator

import cv2
import numpy as np

from app.common.errors import VideoValidationError
from app.modules.analysis.bar_tracker import track_barbell
from app.modules.analysis.kinematics import analyze_kinematics, mark_hidden_landmarks
from app.modules.analysis.pose_tracker import extract_pose_sequence
from app.modules.analysis.video import iter_frames, make_playable
from app.modules.assessment.agent import assess_squat_video
from app.modules.skill.loader import load_skill

ANALYSIS_FPS = 15.0
BAR_TRACKING_LONG_SIDE = 720


def analyze_video(
    video_path: Path,
    metadata: dict[str, Any],
    bar_seed: dict[str, float] | None,
    report: Callable[[int, str], None],
) -> tuple[Path, dict[str, Any]]:
    """Return the file the browser should play and the full analysis result."""
    aspect = metadata["width"] / metadata["height"]

    load_skill()  # report a broken skill file now, not after the slow steps
    report(10, "Preparing the video...")
    video_path = make_playable(video_path)

    joints_stage = "Finding your joints in each frame..."
    report(15, joints_stage)
    expected = max(1.0, metadata["duration_sec"] * ANALYSIS_FPS)
    grays: list[np.ndarray] = []
    timeline: list[tuple[int, float]] = []

    def frames() -> Iterator[tuple[int, float, np.ndarray]]:
        """Feed frames to the pose model one at a time, keeping only small grey copies."""
        for idx, ts, bgr in iter_frames(video_path, ANALYSIS_FPS):
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            scale = BAR_TRACKING_LONG_SIDE / max(gray.shape)
            if scale < 1.0:
                gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            grays.append(gray)
            timeline.append((idx, ts))
            if len(grays) % 10 == 0:
                report(15 + int(45 * min(1.0, len(grays) / expected)), joints_stage)
            yield idx, ts, bgr

    facing_side, pose_frames, framing = extract_pose_sequence(frames(), aspect)
    if len(timeline) < 10:
        raise VideoValidationError("Too few readable frames were found in this video.")

    report(62, "Tracking the barbell...")
    bar_points, bar_summary = track_barbell(grays, timeline, pose_frames, bar_seed)
    mark_hidden_landmarks(pose_frames, bar_points, aspect)

    report(80, "Measuring each rep...")
    reps = analyze_kinematics(pose_frames, bar_points, aspect)

    report(88, "Checking each rep against the rulebook...")
    assessment = assess_squat_video(reps, framing, bar_summary)
    return video_path, {
        "facing_side": facing_side,
        "framing_stats": framing,
        "bar_summary": bar_summary,
        "reps": reps,
        "assessment": assessment,
        "overlay_frames": [
            {
                "timestamp": pose["timestamp"],
                "landmarks": pose["landmarks"],
                "proxies": pose["proxies"],
                "bar": bar,
            }
            for pose, bar in zip(pose_frames, bar_points)
        ],
    }
