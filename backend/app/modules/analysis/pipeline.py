"""The critical path: video -> joints -> bar -> reps -> assessment."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Iterator

import cv2
import numpy as np

from app.common.errors import VideoValidationError
from app.modules.analysis.bar_tracker import combine_summaries, track_barbell
from app.modules.analysis.kinematics import analyze_kinematics, mark_hidden_landmarks
from app.modules.analysis.pose_tracker import build_pose_frames, detect_landmarks, framing_stats
from app.modules.analysis.video import iter_frames, make_playable, split_shots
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

    raw_poses = detect_landmarks(frames())
    if len(timeline) < 10:
        raise VideoValidationError("Too few readable frames were found in this video.")

    # An edited video can change camera angle, so each shot is measured on its own.
    report(62, "Tracking the barbell and measuring each rep...")
    pose_frames: list[dict[str, Any]] = []
    bar_points: list[dict[str, Any]] = []
    reps: list[dict[str, Any]] = []
    shots: list[dict[str, Any]] = []
    for start, end in split_shots(grays):
        side, shot_poses = build_pose_frames(raw_poses[start:end], aspect)
        seed = bar_seed if start == 0 else None  # the user clicks on the first frame
        shot_bar, summary = track_barbell(grays[start:end], timeline[start:end], shot_poses, seed)
        mark_hidden_landmarks(shot_poses, shot_bar, aspect)
        shot_reps = analyze_kinematics(shot_poses, shot_bar, aspect)
        for rep in shot_reps:
            reps.append({**rep, "rep_number": len(reps) + 1})
        shots.append({"side": side, "bar": summary, "frames": end - start, "reps": shot_reps})
        pose_frames += shot_poses
        bar_points += shot_bar

    used = (
        [s for s in shots if any(r["side_view"] for r in s["reps"])]
        or [s for s in shots if s["reps"]]
        or shots
    )
    facing_side = max(used, key=lambda s: s["frames"])["side"]
    bar_summary = combine_summaries([s["bar"] for s in used])
    framing = framing_stats(pose_frames)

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
