"""Stores uploads and runs analyses in the background."""
from __future__ import annotations

import logging
import shutil
import threading
import uuid
from pathlib import Path
from typing import Any, BinaryIO

from app.common.errors import AppError, VideoValidationError
from app.config import settings
from app.modules.analysis.pipeline import analyze_video
from app.modules.analysis.video import inspect_video, save_preview_frame, validate_extension
from app.modules.jobs import store

log = logging.getLogger(__name__)

# Analysis is CPU-heavy, so videos are processed one at a time and others wait their turn.
_analysis_slot = threading.Semaphore(1)


def create_job(filename: str, stream: BinaryIO) -> dict[str, Any]:
    """Save and check an upload. Raises VideoValidationError and leaves no files if it is unusable."""
    ext = validate_extension(filename)
    job_id = uuid.uuid4().hex[:12]
    job_dir = settings.UPLOAD_DIR / job_id
    job_dir.mkdir(parents=True)
    video_path, preview_path = job_dir / f"input{ext}", job_dir / "preview.jpg"
    try:
        size = _save(stream, video_path)
        meta = inspect_video(video_path, max_seconds=settings.MAX_VIDEO_SECONDS)
        save_preview_frame(video_path, preview_path)
    except Exception:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise
    job = {
        "job_id": job_id,
        "filename": filename,
        "video_path": str(video_path),
        "preview_path": str(preview_path),
        "metadata": {
            "width": meta.width,
            "height": meta.height,
            "fps": meta.fps,
            "duration_sec": meta.duration_sec,
            "size_mb": round(size / (1024 * 1024), 2),
        },
        "status": "uploaded",
        "progress": 5,
        "stage": "Ready to analyze.",
        "error": None,
        "result": None,
    }
    store.add(job)
    return job


def _save(stream: BinaryIO, path: Path) -> int:
    limit = int(settings.MAX_VIDEO_MB * 1024 * 1024)
    written = 0
    with path.open("wb") as out:
        while chunk := stream.read(1024 * 1024):
            written += len(chunk)
            if written > limit:
                raise VideoValidationError(
                    f"File exceeds maximum size of {settings.MAX_VIDEO_MB:.0f} MB."
                )
            out.write(chunk)
    return written


def start_analysis(job_id: str, bar_seed: dict[str, float] | None) -> None:
    if store.start(job_id):
        threading.Thread(target=_run, args=(job_id, bar_seed), daemon=True).start()


def _run(job_id: str, bar_seed: dict[str, float] | None) -> None:
    def report(progress: int, stage: str) -> None:
        store.update(job_id, progress=progress, stage=stage)

    with _analysis_slot:
        job = store.get(job_id)
        try:
            playable, result = analyze_video(Path(job["video_path"]), job["metadata"], bar_seed, report)
            store.update(
                job_id,
                video_path=str(playable),
                result=result,
                status="completed",
                progress=100,
                stage="Analysis complete.",
            )
        except AppError as exc:
            store.update(job_id, status="failed", stage="Analysis failed", error=str(exc))
        except Exception:
            log.exception("Analysis of job %s failed", job_id)
            store.update(
                job_id,
                status="failed",
                stage="Analysis failed",
                error="Something went wrong while analyzing this video. Try again, or try another clip.",
            )
