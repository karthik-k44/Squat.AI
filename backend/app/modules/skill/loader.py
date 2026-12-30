from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from app.common.errors import SkillError
from app.config.settings import SKILL_PATH

RULE_FIELDS = ("name", "source_section", "source_quote", "document_standard", "side_view_notes")
SIDE_VIEW_STATUSES = {"assessable", "partial", "cannot_assess"}
MODES = {"measured", "agent", "not_measurable"}


def load_skill_raw(path: Path = SKILL_PATH) -> str:
    if not path.exists():
        raise SkillError(f"Skill file not found: {path.name}")
    return path.read_text(encoding="utf-8")


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_rule(rule: Any, seen: set[str]) -> None:
    if not isinstance(rule, dict) or not rule.get("id"):
        raise SkillError("Every rule in the skill file needs an `id`.")
    rid = rule["id"]
    if rid in seen:
        raise SkillError(f"Rule id '{rid}' is used twice in the skill file.")
    seen.add(rid)
    for field in RULE_FIELDS:
        if not rule.get(field):
            raise SkillError(f"Rule '{rid}' is missing `{field}`.")
    if rule.get("side_view_status") not in SIDE_VIEW_STATUSES:
        raise SkillError(f"Rule '{rid}' has an invalid `side_view_status`.")
    if rule["side_view_status"] == "cannot_assess":
        return

    ev = rule.get("evaluation") or {}
    if ev.get("mode") not in MODES:
        raise SkillError(f"Rule '{rid}' needs `evaluation.mode`: measured, agent or not_measurable.")
    if ev["mode"] == "not_measurable":
        return
    if not ev.get("metric"):
        raise SkillError(f"Rule '{rid}' needs `evaluation.metric`.")
    if ev["mode"] == "measured" and not any(_is_number(ev.get(k)) for k in ("pass_min", "pass_max")):
        raise SkillError(f"Rule '{rid}' needs a number in `pass_min` or `pass_max`.")
    for key in ("pass_min", "pass_max", "margin"):
        if ev.get(key) is not None and not _is_number(ev[key]):
            raise SkillError(f"Rule '{rid}': `{key}` must be a number.")
    for need in ev.get("requires", []):
        if not isinstance(need, dict) or "metric" not in need or not _is_number(need.get("min")):
            raise SkillError(f"Rule '{rid}': each `requires` entry needs `metric` and `min`.")


def load_skill(path: Path = SKILL_PATH) -> dict[str, Any]:
    """Read and check the skill from disk on every call, so edits apply to the next analysis."""
    try:
        data = yaml.safe_load(load_skill_raw(path))
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f" near line {mark.line + 1}" if mark else ""
        raise SkillError(f"The skill file is not valid YAML{where}.") from exc
    if not isinstance(data, dict) or not isinstance(data.get("criteria"), list) or not data["criteria"]:
        raise SkillError("The skill file has no `criteria` list.")
    seen: set[str] = set()
    for rule in data["criteria"]:
        _check_rule(rule, seen)
    return data
