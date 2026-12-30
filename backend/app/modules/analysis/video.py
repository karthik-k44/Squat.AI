from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import cv2
import numpy as np

try:
    import imageio_ffmpeg
except ImportError:
    imageio_ffmpeg = None

from app.common.errors import VideoValidationError

ANALYSIS_LONG_SIDE = 960  # frames are shrunk to this before analysis
PLAYBACK_LONG_SIDE = 1280
# A cut changes the picture a lot (mean grey level change, 0-255) and far more than the frames around
# it. Test clips: cuts 22-38 and 19+ times their surroundings; a fast camera swing 35 but only 2 times.
CUT_THRESHOLD = 15.0
CUT_CONTRAST = 4.0
SUPPORTED_EXTENSIONS = {".mp4", ".mov", ".webm", ".avi", ".m4v"}


@dataclass
class VideoMetadata:
    width: int
    height: int
    fps: float
    duration_sec: float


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

        # Phone videos store a rotation flag, so trust the decoded picture over the header size.
        ok, first = cap.read()
        if not ok or first is None:
            raise VideoValidationError("The video file is damaged or contains no picture.")
        height, width = first.shape[:2]
        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)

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
            duration_sec=round(duration_sec, 3),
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


def _plays_in_browser(video_path: Path) -> bool:
    ext = video_path.suffix.lower()
    if ext == ".webm":
        return True
    if ext not in {".mp4", ".m4v"}:
        return False
    cap = cv2.VideoCapture(str(video_path))
    try:
        code = int(cap.get(cv2.CAP_PROP_FOURCC) or 0)
    finally:
        cap.release()
    return "".join(chr((code >> 8 * k) & 0xFF) for k in range(4)).lower() in {"avc1", "h264"}


def make_playable(video_path: Path) -> Path:
    """
    Return a file every browser can play. iPhone HEVC, MOV and AVI uploads are converted to H.264
    MP4; the converted file is then used for both analysis and playback so they stay in sync.
    """
    if _plays_in_browser(video_path):
        return video_path
    out = video_path.with_name("playback.mp4")
    if out.exists():
        return out
    if imageio_ffmpeg is None:
        raise VideoValidationError(
            "This video needs converting before it can be shown, and the converter is not installed. "
            "Please upload an H.264 MP4."
        )
    partial = out.with_name("converting.mp4")
    fit = f"scale='min({PLAYBACK_LONG_SIDE},iw)':'min({PLAYBACK_LONG_SIDE},ih)'"
    cmd = [
        imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-nostdin", "-y", "-i", str(video_path),
        "-an", "-vf", f"{fit}:force_original_aspect_ratio=decrease:force_divisible_by=2",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(partial),
    ]  # fmt: skip
    try:
        subprocess.run(cmd, check=True, capture_output=True, timeout=300)
    except (subprocess.SubprocessError, OSError) as exc:
        partial.unlink(missing_ok=True)
        raise VideoValidationError(
            "This video could not be converted for playback. Please upload an H.264 MP4."
        ) from exc
    partial.replace(out)
    return out


def iter_frames(
    video_path: Path, target_fps: float | None = None, long_side: int = ANALYSIS_LONG_SIDE
) -> Iterator[tuple[int, float, np.ndarray]]:
    """Yield (frame_index, timestamp_sec, bgr_frame) at a reduced frame rate and size."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise VideoValidationError(f"Could not open video: {video_path.name}")
    try:
        native_fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
        if native_fps <= 0.1 or native_fps > 240:
            native_fps = 30.0
        gap = 1.0 / target_fps if target_fps else 0.0

        first_ts: float | None = None
        previous = last_kept = -1.0
        idx = -1
        while cap.grab():
            idx += 1
            # Phones record at a variable frame rate, so use each frame's own timestamp.
            ts = float(cap.get(cv2.CAP_PROP_POS_MSEC) or 0.0) / 1000.0
            first_ts = ts if first_ts is None else first_ts
            ts -= first_ts
            if ts <= previous and idx > 0:
                ts = previous + 1.0 / native_fps
            previous = ts
            if last_kept >= 0 and ts - last_kept < gap * 0.95:
                continue
            ok, frame = cap.retrieve()
            if not ok or frame is None:
                continue
            last_kept = ts
            scale = long_side / max(frame.shape[:2])
            if scale < 1.0:
                frame = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            yield idx, round(ts, 4), frame
    finally:
        cap.release()


def split_shots(grays: list[np.ndarray]) -> list[tuple[int, int]]:
    """
    Split an edited video at its cuts, as (start, end) frame ranges covering every frame. Each frame
    of a cross-fade becomes its own tiny shot, which is too short to contain a rep.
    """
    small = [cv2.resize(g, (64, 64), interpolation=cv2.INTER_AREA).astype(np.float32) for g in grays]
    change = np.array([0.0, *(np.abs(b - a).mean() for a, b in zip(small, small[1:]))])

    def is_cut(i: int) -> bool:
        around = np.concatenate([change[max(1, i - 10) : max(1, i - 3)], change[i + 4 : i + 11]])
        usual = float(np.median(around)) if len(around) else 0.0
        return change[i] > max(CUT_THRESHOLD, CUT_CONTRAST * usual)

    cuts = [i for i in range(1, len(small)) if is_cut(i)]
    edges = [0, *cuts, len(grays)]
    return list(zip(edges, edges[1:]))
