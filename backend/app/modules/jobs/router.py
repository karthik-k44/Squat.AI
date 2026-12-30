from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.common.errors import AppError
from app.modules.jobs import service, store
from app.modules.jobs.schemas import AnalyzeRequest

log = logging.getLogger(__name__)
router = APIRouter(tags=["jobs"])

PUBLIC_FIELDS = ("job_id", "filename", "metadata", "status", "progress", "stage", "error", "result")


def _public(job: dict[str, Any]) -> dict[str, Any]:
    base = f"/api/jobs/{job['job_id']}"
    return {
        **{field: job[field] for field in PUBLIC_FIELDS},
        "video_url": f"{base}/video",
        "preview_url": f"{base}/preview",
    }


def _find(job_id: str) -> dict[str, Any]:
    job = store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    return job


def _file(path: str) -> FileResponse:
    if not Path(path).is_file():
        raise HTTPException(status_code=404, detail="File not found.")
    return FileResponse(path)


@router.post("/upload")
def upload_video(file: UploadFile = File(...)) -> dict[str, Any]:
    try:
        return _public(service.create_job(file.filename or "", file.file))
    except AppError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        log.exception("Upload failed")
        raise HTTPException(
            status_code=500, detail="The video could not be saved. Please try again."
        ) from exc


@router.post("/jobs/{job_id}/analyze")
def start_analysis(job_id: str, payload: AnalyzeRequest | None = None) -> dict[str, Any]:
    _find(job_id)
    seed = payload.bar_seed.model_dump() if payload and payload.bar_seed else None
    service.start_analysis(job_id, seed)
    return {"job_id": job_id, "status": "processing"}


@router.get("/jobs/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    return _public(_find(job_id))


@router.get("/jobs/{job_id}/video")
def get_video(job_id: str) -> FileResponse:
    return _file(_find(job_id)["video_path"])


@router.get("/jobs/{job_id}/preview")
def get_preview(job_id: str) -> FileResponse:
    return _file(_find(job_id)["preview_path"])
