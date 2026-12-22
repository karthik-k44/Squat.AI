from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_PATH = REPO_ROOT / "skills" / "squat_standards.yaml"


def load_skill_raw(path: Path = SKILL_PATH) -> str:
    """Read the raw YAML skill directly from disk so edits take effect immediately."""
    if not path.exists():
        raise FileNotFoundError(f"Skill file not found at {path}")
    return path.read_text(encoding="utf-8")


def load_skill(path: Path = SKILL_PATH) -> dict[str, Any]:
    """Parse the skill YAML fresh from disk on every call."""
    raw = load_skill_raw(path)
    data = yaml.safe_load(raw)
    if not isinstance(data, dict) or "criteria" not in data:
        raise ValueError(f"Invalid skill YAML structure in {path}")
    return data


def get_criteria_by_id(skill: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {c["id"]: c for c in skill.get("criteria", []) if isinstance(c, dict) and "id" in c}
