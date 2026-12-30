"""Paths and environment settings. `.env` is read once, when this module is first imported."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent
load_dotenv(BACKEND_DIR / ".env")

UPLOAD_DIR = BACKEND_DIR / "uploads"
POSE_MODEL_PATH = BACKEND_DIR / "models" / "pose_landmarker_full.task"
SKILL_PATH = REPO_ROOT / "skills" / "squat_standards.yaml"
FRONTEND_DIST = REPO_ROOT / "frontend" / "dist"

MAX_VIDEO_MB = float(os.getenv("MAX_VIDEO_MB", "150"))
MAX_VIDEO_SECONDS = float(os.getenv("MAX_VIDEO_SECONDS", "90"))
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if origin.strip()
]

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "").strip() or "gemini-3.5-flash-lite"
