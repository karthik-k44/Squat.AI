from __future__ import annotations

import os
import shutil
import threading
import uuid
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel

from agent import assess_squat_video, is_llm_configured
from bar_tracker import track_barbell
from kinematics import analyze_kinematics
from pose_tracker import PoseDependencyError, extract_pose_sequence, is_mediapipe_available
from skill_loader import SKILL_PATH, load_skill, load_skill_raw
from video_processor import (
    SUPPORTED_EXTENSIONS,
    VideoValidationError,
    inspect_video,
    iter_frames,
    save_preview_frame,
    validate_extension,
)

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

MAX_VIDEO_MB = float(os.getenv("MAX_VIDEO_MB", "150"))
MAX_VIDEO_SECONDS = float(os.getenv("MAX_VIDEO_SECONDS", "90"))
TARGET_ANALYSIS_FPS = 15.0

cors_raw = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
CORS_ORIGINS = [o.strip() for o in cors_raw.split(",") if o.strip()]

app = FastAPI(title="Squat.AI API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory job store (sufficient for single-node prototype)
JOBS: dict[str, dict[str, Any]] = {}
JOBS_LOCK = threading.Lock()


class BarSeed(BaseModel):
    x: float
    y: float


class AnalyzeRequest(BaseModel):
    bar_seed: BarSeed | None = None


def _update_job(job_id: str, **fields: Any) -> None:
    with JOBS_LOCK:
        if job_id in JOBS:
            JOBS[job_id].update(fields)


def _run_pipeline(job_id: str, bar_seed: dict[str, float] | None) -> None:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return
        video_path = Path(job["video_path"])
        meta = job["metadata"]

    try:
        _update_job(job_id, status="processing", progress=12, stage="Decoding video frames...")
        frames = list(iter_frames(video_path, target_fps=TARGET_ANALYSIS_FPS))
        if not frames:
            raise VideoValidationError("No readable video frames found.")

        eff_fps = len(frames) / max(0.1, meta["duration_sec"])

        _update_job(job_id, progress=30, stage="Running MediaPipe Pose landmark tracking...")
        facing_side, pose_frames, framing_stats = extract_pose_sequence(frames)

        _update_job(job_id, progress=58, stage="Tracking barbell path (OpenCV)...")
        bar_points, bar_summary = track_barbell(frames, pose_frames, user_seed=bar_seed)

        _update_job(job_id, progress=76, stage="Segmenting reps & computing kinematics...")
        reps, kin_summary = analyze_kinematics(
            pose_frames, bar_points, meta["aspect_ratio"], eff_fps
        )

        _update_job(job_id, progress=88, stage="Assessing reps against skill document...")
        assessment = assess_squat_video(reps, framing_stats, bar_summary)

        # Merge bar points into frame timeline for crisp synced frontend canvas overlay
        overlay_frames: list[dict[str, Any]] = []
        for i, pf in enumerate(pose_frames):
            bp = bar_points[i] if i < len(bar_points) else None
            overlay_frames.append(
                {
                    "frame_idx": pf["frame_idx"],
                    "timestamp": pf["timestamp"],
                    "detected": pf["detected"],
                    "landmarks": pf["landmarks"],
                    "proxies": pf["proxies"],
                    "bar": bp,
                }
            )

        _update_job(
            job_id,
            status="completed",
            progress=100,
            stage="Analysis complete.",
            error=None,
            result={
                "facing_side": facing_side,
                "effective_fps": round(eff_fps, 2),
                "framing_stats": framing_stats,
                "bar_summary": bar_summary,
                "kinematics_summary": kin_summary,
                "reps": reps,
                "assessment": assessment,
                "overlay_frames": overlay_frames,
            },
        )
    except PoseDependencyError as exc:
        _update_job(job_id, status="failed", progress=0, stage="Dependency missing", error=str(exc))
    except Exception as exc:
        _update_job(job_id, status="failed", progress=0, stage="Analysis failed", error=str(exc))


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "mediapipe_available": is_mediapipe_available(),
        "llm_configured": is_llm_configured(),
        "skill_path": str(SKILL_PATH),
        "skill_exists": SKILL_PATH.exists(),
        "limits": {
            "max_video_mb": MAX_VIDEO_MB,
            "max_video_seconds": MAX_VIDEO_SECONDS,
            "supported_formats": sorted(SUPPORTED_EXTENSIONS),
        },
    }


@app.get("/api/skill")
def get_skill() -> dict[str, Any]:
    try:
        return load_skill()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to load skill YAML: {exc}")


@app.get("/api/skill/raw", response_class=PlainTextResponse)
def get_skill_raw() -> str:
    try:
        return load_skill_raw()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to read skill YAML: {exc}")


@app.post("/api/upload")
async def upload_video(file: UploadFile = File(...)) -> dict[str, Any]:
    try:
        ext = validate_extension(file.filename or "")
    except VideoValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    job_id = uuid.uuid4().hex[:12]
    job_dir = UPLOAD_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    video_path = job_dir / f"input{ext}"
    preview_path = job_dir / "preview.jpg"

    max_bytes = int(MAX_VIDEO_MB * 1024 * 1024)
    total_written = 0

    try:
        with video_path.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total_written += len(chunk)
                if total_written > max_bytes:
                    raise VideoValidationError(
                        f"File exceeds maximum size of {MAX_VIDEO_MB:.0f} MB."
                    )
                out.write(chunk)

        meta = inspect_video(video_path, max_seconds=MAX_VIDEO_SECONDS)
        save_preview_frame(video_path, preview_path, frame_index=0)
    except VideoValidationError as exc:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=f"Failed to store video: {exc}")

    job_record = {
        "job_id": job_id,
        "filename": file.filename,
        "video_path": str(video_path),
        "preview_path": str(preview_path),
        "metadata": {
            "width": meta.width,
            "height": meta.height,
            "fps": meta.fps,
            "frame_count": meta.frame_count,
            "duration_sec": meta.duration_sec,
            "aspect_ratio": meta.aspect_ratio,
            "is_landscape": meta.is_landscape,
            "size_mb": round(total_written / (1024 * 1024), 2),
        },
        "status": "uploaded",
        "progress": 5,
        "stage": "Uploaded. Ready to analyze (optionally click the barbell end to seed tracking).",
        "error": None,
        "result": None,
    }
    with JOBS_LOCK:
        JOBS[job_id] = job_record

    return {
        "job_id": job_id,
        "filename": file.filename,
        "metadata": job_record["metadata"],
        "status": job_record["status"],
        "preview_url": f"/api/jobs/{job_id}/preview",
        "video_url": f"/api/jobs/{job_id}/video",
    }


@app.post("/api/jobs/{job_id}/analyze")
def start_analysis(job_id: str, payload: AnalyzeRequest | None = None) -> dict[str, Any]:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        if job["status"] == "processing":
            return {"job_id": job_id, "status": "processing", "message": "Analysis already running."}
        job["status"] = "processing"
        job["progress"] = 8
        job["stage"] = "Queued for analysis..."
        job["error"] = None

    seed = payload.bar_seed.model_dump() if payload and payload.bar_seed else None
    thread = threading.Thread(target=_run_pipeline, args=(job_id, seed), daemon=True)
    thread.start()
    return {"job_id": job_id, "status": "processing"}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        return {
            "job_id": job["job_id"],
            "filename": job["filename"],
            "metadata": job["metadata"],
            "status": job["status"],
            "progress": job["progress"],
            "stage": job["stage"],
            "error": job["error"],
            "video_url": f"/api/jobs/{job_id}/video",
            "preview_url": f"/api/jobs/{job_id}/preview",
            "result": job["result"],
        }


@app.get("/api/jobs/{job_id}/video")
def stream_video(job_id: str) -> FileResponse:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        video_path = Path(job["video_path"])
    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Video file not found.")
    return FileResponse(video_path)


@app.get("/api/jobs/{job_id}/preview")
def get_preview(job_id: str) -> FileResponse:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        preview_path = Path(job["preview_path"])
    if not preview_path.exists():
        raise HTTPException(status_code=404, detail="Preview image not found.")
    return FileResponse(preview_path, media_type="image/jpeg")
