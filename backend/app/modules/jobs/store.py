"""In-memory job store. Enough for one local server; a restart forgets every job."""
from __future__ import annotations

import threading
from typing import Any

_jobs: dict[str, dict[str, Any]] = {}
_lock = threading.Lock()


def add(job: dict[str, Any]) -> None:
    with _lock:
        _jobs[job["job_id"]] = job


def get(job_id: str) -> dict[str, Any] | None:
    """Return a copy, so callers never see a half-applied update."""
    with _lock:
        job = _jobs.get(job_id)
        return dict(job) if job else None


def update(job_id: str, **fields: Any) -> None:
    with _lock:
        if job_id in _jobs:
            _jobs[job_id].update(fields)


def start(job_id: str) -> bool:
    """Mark a job as processing. Returns False if it already was."""
    with _lock:
        job = _jobs[job_id]
        if job["status"] == "processing":
            return False
        job.update(status="processing", progress=8, stage="Waiting to start...", error=None)
        return True
