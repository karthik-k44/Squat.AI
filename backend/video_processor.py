from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import cv2
import numpy as np

SUPPORTED_EXTENSIONS = {".mp4", ".mov", ".webm", ".avi", ".m4v"}


@dataclass
class VideoMetadata:
    width: int
    height: int
    fps: float
    frame_count: int
    duration_sec: float
    aspect_ratio: float
    is_landscape: bool


class VideoValidationError(ValueError):
    """Raised when an uploaded video cannot be decoded or violates limits."""


def validate_extension(filename: str) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        allowed = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise VideoValidationError(
            f"Unsupported video format '{ext or 'unknown'}'. Supported formats: {allowed}."
        )
    return ext


def inspect_video(video_path: Path, max_seconds: float = 90.0) -> VideoMetadata:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise VideoValidationError(
            "Unable to decode video file. Please upload a valid H.264 MP4, MOV, or WebM file."
        )
    try:
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

        if width <= 0 or height <= 0:
            raise VideoValidationError("Video has invalid frame dimensions.")

        if fps <= 0.1 or fps > 240:
            fps = 30.0

        # Fallback frame count scan if container header lacks it (common with WebM)
        if frame_count <= 0:
            count = 0
            while count < int(max_seconds * fps) + 120:
                ok = cap.grab()
                if not ok:
                    break
                count += 1
            frame_count = count

        if frame_count < 10:
            raise VideoValidationError("Video is too short to analyze (fewer than 10 frames).")

        duration_sec = frame_count / fps
        if duration_sec > max_seconds:
            raise VideoValidationError(
                f"Video duration ({duration_sec:.1f}s) exceeds the {max_seconds:.0f}s limit. "
                "Please trim to a single set."
            )

        return VideoMetadata(
            width=width,
            height=height,
            fps=round(fps, 3),
            frame_count=frame_count,
            duration_sec=round(duration_sec, 3),
            aspect_ratio=round(width / height, 3),
            is_landscape=width >= height,
        )
    finally:
        cap.release()


def save_preview_frame(video_path: Path, out_path: Path, frame_index: int = 0) -> bool:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return False
    try:
        if frame_index > 0:
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
        ok, frame = cap.read()
        if not ok or frame is None:
            return False
        out_path.parent.mkdir(parents=True, exist_ok=True)
        return bool(cv2.imwrite(str(out_path), frame, [cv2.IMWRITE_JPEG_QUALITY, 88]))
    finally:
        cap.release()


def iter_frames(
    video_path: Path, target_fps: float | None = None
) -> Iterator[tuple[int, float, np.ndarray]]:
    """Yield (frame_index, timestamp_sec, bgr_frame), optionally downsampling fps."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise VideoValidationError(f"Could not open video: {video_path}")
    try:
        native_fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
        if native_fps <= 0.1 or native_fps > 240:
            native_fps = 30.0
        step = 1
        if target_fps and native_fps > target_fps * 1.25:
            step = max(1, int(round(native_fps / target_fps)))

        idx = 0
        while True:
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            if idx % step == 0:
                yield idx, round(idx / native_fps, 4), frame
            idx += 1
    finally:
        cap.release()
