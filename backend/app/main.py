"""Application entry point: `uvicorn app.main:app` (run from the backend folder)."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import web
from app.config import settings
from app.modules.jobs.router import router as jobs_router
from app.modules.skill.router import router as skill_router
from app.modules.system.router import router as system_router


def create_app() -> FastAPI:
    app = FastAPI(title="Squat.AI API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for router in (system_router, skill_router, jobs_router):
        app.include_router(router, prefix="/api")
    app.include_router(web.router)  # last: it answers every path the API did not
    return app


app = create_app()
