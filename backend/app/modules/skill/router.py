from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse

from app.common.errors import SkillError
from app.modules.skill.loader import load_skill, load_skill_raw

router = APIRouter(prefix="/skill", tags=["skill"])


@router.get("")
def get_skill() -> dict[str, Any]:
    try:
        return load_skill()
    except SkillError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/raw", response_class=PlainTextResponse)
def get_skill_raw() -> str:
    try:
        return load_skill_raw()
    except SkillError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
