from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.config import settings
from app.modules.analysis.pose_tracker import is_mediapipe_available
from app.modules.analysis.video import SUPPORTED_EXTENSIONS
from app.modules.assessment.agent import is_llm_configured

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "mediapipe_available": is_mediapipe_available(),
        "llm_configured": is_llm_configured(),
        "limits": {
            "max_video_mb": settings.MAX_VIDEO_MB,
            "max_video_seconds": settings.MAX_VIDEO_SECONDS,
            "supported_formats": sorted(SUPPORTED_EXTENSIONS),
        },
    }
