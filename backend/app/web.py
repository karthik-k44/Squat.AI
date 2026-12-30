"""Serves the built frontend, so the app and its API share one port."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.config import settings

router = APIRouter(include_in_schema=False)


@router.get("/{path:path}")
def serve_frontend(path: str) -> FileResponse:
    if path == "api" or path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found.")
    dist = settings.FRONTEND_DIST.resolve()
    index = dist / "index.html"
    if not index.is_file():
        raise HTTPException(
            status_code=503, detail="The frontend is not built. Run `npm run dev` from the project root."
        )
    requested = (dist / path).resolve()
    if requested.is_file() and requested.is_relative_to(dist):
        return FileResponse(requested)
    return FileResponse(index)
