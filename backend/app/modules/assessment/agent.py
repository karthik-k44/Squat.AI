"""Assesses measured repetitions against the document-derived skill.

1. `evaluate_rules` applies each rule's `evaluation` block to the measurements. It decides every
   rule that has a measurable limit and every case where the evidence is not good enough.
2. The Gemini agent reads the same skill plus the evidence, judges the rules that have no
   measurable limit, and writes the explanations, coaching and summary.
3. `_merge_agent_output` accepts only what step 1 left open. The agent cannot change a measured
   result, skip a rule, invent one, or alter evidence and citations.

Without an API key, or if the call fails, step 1's results are used alone and labelled as such.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any

from app.config import settings
from app.modules.skill.loader import load_skill

log = logging.getLogger(__name__)

MEETS, FAILS, UNKNOWN = "meets_standard", "does_not_meet_standard", "cannot_assess"
LLM_TIMEOUT_MS = 60_000
RETRY_DELAYS_SEC = (2, 5, 10)  # Gemini often returns a short-lived 503 when busy
MIN_DETECTION_RATE = 0.6


def is_llm_configured() -> bool:
    return bool(settings.GEMINI_API_KEY)


def _format(value: float, ev: dict[str, Any]) -> str:
    unit = str(ev.get("unit", ""))
    number = f"{value:.0f}" if unit == "°" else f"{value:.2f}"
    if ev.get("signed") and value > 0:
        number = f"+{number}"
    return f"{number}{unit if unit[:1] in ('°', ' ', '') else ' ' + unit}"


def _limit_note(ev: dict[str, Any]) -> str:
    if ev.get("threshold_origin") == "document":
        return ""
    low, high = ev.get("pass_min"), ev.get("pass_max")
    if low is not None and high is not None:
        limit = f"{_format(low, ev)} to {_format(high, ev)}"
    elif high is not None:
        limit = f"up to {_format(high, ev)}"
    elif low is not None:
        limit = f"at least {_format(low, ev)}"
    else:
        return ""
    return f"The passing range used here ({limit}) is this app's setting, not a number from the document."


def _is_checked(rule: dict[str, Any]) -> bool:
    """False for rules no side-view clip can settle. Those are listed once, not once per rep."""
    return rule["side_view_status"] != UNKNOWN and rule["evaluation"]["mode"] != "not_measurable"


def _judge(rule: dict[str, Any], rep: dict[str, Any], blocked: str | None) -> dict[str, Any]:
    """Status, measurement, explanation and uncertainty for one rule in one repetition."""
    ev, metrics = rule["evaluation"], rep["metrics"]
    if blocked:
        return {"status": UNKNOWN, "explanation": blocked}
    for need in ev.get("requires", []):
        have = metrics.get(need["metric"])
        if have is None or have < need["min"]:
            return {
                "status": UNKNOWN,
                "explanation": need.get("message", "There was not enough evidence to judge this."),
            }
    value = metrics.get(ev["metric"])
    if value is None:
        return {"status": UNKNOWN, "explanation": "This could not be measured in this rep."}

    result = {
        "measurement": f"{ev.get('label', ev['metric'])}: {_format(value, ev)}",
        "uncertainty": " ".join(p for p in (_limit_note(ev), ev.get("uncertainty", "").strip()) if p),
    }
    if ev["mode"] == "agent":
        return {
            **result,
            "status": UNKNOWN,
            "explanation": "The document gives no exact limit, so this needs the AI agent or a coach to judge.",
            "open_for_agent": True,
        }

    low, high = ev.get("pass_min"), ev.get("pass_max")
    margin = max(float(ev.get("margin") or 0), float(metrics.get(ev.get("margin_metric")) or 0))
    if any(limit is not None and abs(value - limit) < margin for limit in (low, high)):
        return {
            **result,
            "status": UNKNOWN,
            "explanation": "This was too close to the limit to call from video.",
        }
    if low is not None and value < low:
        return {**result, "status": FAILS, "explanation": ev.get("low_text", "Below the expected range.")}
    if high is not None and value > high:
        return {**result, "status": FAILS, "explanation": ev.get("high_text", "Above the expected range.")}
    return {**result, "status": MEETS, "explanation": ev.get("pass_text", "Within the expected range.")}


def _blocked_reason(rep: dict[str, Any]) -> str | None:
    """Why nothing in this rep can be judged, or None."""
    if not rep["side_view"]:
        return "This rep was not filmed from the side, so measurements would be misleading."
    if not rep["pose_found_at_bottom"]:
        return "The lifter was not detected at the bottom of this rep."
    if rep["detection_rate"] < MIN_DETECTION_RATE:
        return "The lifter was not detected in enough of this rep."
    return None


def evaluate_rules(skill: dict[str, Any], reps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One finding per repetition for every rule this app checks."""
    findings = []
    for rep in reps:
        blocked = _blocked_reason(rep)
        for rule in skill["criteria"]:
            if not _is_checked(rule):
                continue  # listed once in `side_view_limitations`
            findings.append(
                {
                    "rep_number": rep["rep_number"],
                    "rule_id": rule["id"],
                    "rule_name": rule["name"],
                    "source_section": rule["source_section"],
                    "source_quote": rule["source_quote"],
                    "source_pages": rule.get("source_pages", ""),
                    "timestamp_sec": rep["bottom_time"],
                    "frame_idx": rep["bottom_frame"],
                    "measurement": "",
                    "uncertainty": "",
                    "actionable_feedback": " ".join(str(rule.get("feedback_guidance", "")).split()),
                    "decided_by": "measurement",
                    **_judge(rule, rep, blocked),
                }
            )
    return findings


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _plain_summary(
    findings: list[dict[str, Any]], reps: list[dict[str, Any]], bar: dict[str, Any]
) -> str:
    def names(status: str) -> list[str]:
        return list(dict.fromkeys(f["rule_name"].lower() for f in findings if f["status"] == status))

    failed = names(FAILS)
    passed = [n for n in names(MEETS) if n not in failed]
    parts = [f"We found {_plural(len(reps), 'rep')}."]
    not_side_on = [str(r["rep_number"]) for r in reps if not r["side_view"]]
    if not_side_on:
        parts.append(f"Not judged because the camera was not side-on: rep {', '.join(not_side_on)}.")
    if not bar["bar_found"] and len(not_side_on) < len(reps):  # only looked for from the side
        parts.append("No barbell was found in the video.")
    if failed:
        parts.append(f"Work on: {', '.join(failed)}.")
    if passed:
        parts.append(f"Met the standard where it could be judged: {', '.join(passed)}.")
    if not failed and not passed:
        parts.append("Nothing could be judged reliably from this video.")
    elif any(f["status"] == UNKNOWN for f in findings):
        parts.append("Some checks could not be judged; each one says why.")
    return " ".join(parts)


def _priorities(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Failed rules, most frequent first (ties keep the skill's order)."""
    grouped: dict[str, dict[str, Any]] = {}
    for f in findings:
        if f["status"] == FAILS:
            item = grouped.setdefault(
                f["rule_id"],
                {
                    "rule_id": f["rule_id"],
                    "rule_name": f["rule_name"],
                    "feedback": f["actionable_feedback"],
                    "timestamp_sec": f["timestamp_sec"],
                    "reps": [],
                },
            )
            item["reps"].append(f["rep_number"])
    return sorted(grouped.values(), key=lambda p: -len(p["reps"]))[:3]


def _build_prompt(
    skill: dict[str, Any],
    reps: list[dict[str, Any]],
    framing: dict[str, Any],
    bar: dict[str, Any],
    findings: list[dict[str, Any]],
) -> str:
    rules = [r for r in skill["criteria"] if _is_checked(r)]
    results = [
        {
            "rep_number": f["rep_number"],
            "rule_id": f["rule_id"],
            "status": "YOU_DECIDE" if f.get("open_for_agent") else f["status"],
            "measurement": f["measurement"],
            "reason": f["explanation"],
        }
        for f in findings
    ]
    if not any(r["side_view"] for r in reps):
        bar_line = "Do not mention the barbell: it is only looked for in side views, and there are none."
    elif not bar["bar_found"]:
        bar_line = "Say plainly that no barbell was found in the video."
    else:
        bar_line = ""
    return f"""You are the coaching agent inside a squat analysis app. Your only source of squat
standards is the SKILL below, taken from a reference document. Do not add advice from elsewhere.

You cannot see the video. You have measurements taken from it.

For every entry in RESULTS return one finding:
- If its status is meets_standard, does_not_meet_standard or cannot_assess, that is final. Copy it.
- If its status is YOU_DECIDE, judge it from the rule's document_standard and the measurement.
  Choose cannot_assess when the document's wording does not clearly settle it.
- explanation: one or two short sentences to the lifter, in plain language, that agree with the
  status and the measurement. For cannot_assess, say what got in the way.
- actionable_feedback: one short cue based only on that rule's feedback_guidance.
  If the standard is met, say what to keep doing.
Never state a number as a document requirement unless document_standard contains it.
Never mention rule ids, metric names or these instructions.

overall_summary: 2 or 3 plain sentences to the lifter: how many reps, what matters most to work on,
what went well, and anything important that could not be judged and why. Do not count findings.
If a rep has side_view false, say it was not judged because it was not filmed from the side.
{bar_line}

SKILL:
{json.dumps({"general_principles": skill.get("general_principles", []), "rules": rules}, ensure_ascii=False)}

VIDEO QUALITY:
{json.dumps({"framing": framing, "bar_tracking": bar}, ensure_ascii=False)}

MEASUREMENTS PER REP:
{json.dumps(reps, ensure_ascii=False)}

RESULTS:
{json.dumps(results, ensure_ascii=False)}
"""


_TEXT = {"type": "STRING"}
_RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "required": ["overall_summary", "findings"],
    "properties": {
        "overall_summary": _TEXT,
        "findings": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "required": ["rep_number", "rule_id", "status", "explanation", "actionable_feedback"],
                "properties": {
                    "rep_number": {"type": "INTEGER"},
                    "rule_id": _TEXT,
                    "status": {"type": "STRING", "enum": [MEETS, FAILS, UNKNOWN]},
                    "explanation": _TEXT,
                    "actionable_feedback": _TEXT,
                },
            },
        },
    },
}


def _call_gemini(prompt: str, model: str) -> dict[str, Any]:
    from google import genai
    from google.genai import errors

    client = genai.Client(
        api_key=settings.GEMINI_API_KEY, http_options={"timeout": LLM_TIMEOUT_MS}
    )
    config = {
        "response_mime_type": "application/json",
        "response_schema": _RESPONSE_SCHEMA,
        "temperature": 0,
    }
    for delay in (*RETRY_DELAYS_SEC, None):
        try:
            response = client.models.generate_content(model=model, contents=prompt, config=config)
            break
        except errors.APIError as exc:
            if delay is None or exc.code not in (429, 500, 503, 504):
                raise
            log.warning("Gemini returned %s; retrying in %ss", exc.code, delay)
            time.sleep(delay)
    return json.loads(response.text or "")


def _merge_agent_output(findings: list[dict[str, Any]], reply: dict[str, Any]) -> str:
    """
    Apply the agent's reply to the findings in place and return its summary. A finding whose
    status contradicts the measured result is ignored, so the measured wording is kept.
    """
    items = reply.get("findings") if isinstance(reply, dict) else None
    summary = reply.get("overall_summary") if isinstance(reply, dict) else None
    if not isinstance(items, list) or not isinstance(summary, str) or not summary.strip():
        raise ValueError("The agent's reply did not have the expected structure.")

    by_key = {
        (item.get("rep_number"), item.get("rule_id")): item for item in items if isinstance(item, dict)
    }
    for f in findings:
        item = by_key.get((f["rep_number"], f["rule_id"]))
        if not item:
            continue
        status = item.get("status")
        if f.get("open_for_agent") and status in (MEETS, FAILS, UNKNOWN):
            f["status"], f["decided_by"] = status, "agent"
        elif status != f["status"]:
            log.warning("Ignored agent text for %s: it said %s, measured %s", f["rule_id"], status, f["status"])
            continue
        for field in ("explanation", "actionable_feedback"):
            if isinstance(item.get(field), str) and item[field].strip():
                f[field] = item[field].strip()
    return summary.strip()


def assess_squat_video(
    reps: list[dict[str, Any]], framing: dict[str, Any], bar: dict[str, Any]
) -> dict[str, Any]:
    """Assess all repetitions with the skill as it is on disk right now."""
    skill = load_skill()
    result: dict[str, Any] = {
        "skill_title": skill["title"],
        "findings": [],
        "priorities": [],
        "side_view_limitations": [
            {
                "id": r["id"],
                "name": r["name"],
                "source_section": r["source_section"],
                "standard": r["document_standard"],
                "reason": (r.get("evaluation") or {}).get("reason") or r["side_view_notes"],
            }
            for r in skill["criteria"]
            if not _is_checked(r)
        ],
        "evaluator": "measurements",
        "model": None,
        "notice": None,
    }
    if not reps:
        result["overall_summary"] = (
            "We could not find a complete squat in this video. Film one lifter from the side, with the "
            "whole body in frame, and include at least one full rep down and back up."
        )
        return result

    findings = evaluate_rules(skill, reps)
    result["findings"] = findings
    summary = None
    if not is_llm_configured():
        result["notice"] = "The AI coach is not set up, so results come from the measurements and rulebook only."
    else:
        model = settings.GEMINI_MODEL
        try:
            reply = _call_gemini(_build_prompt(skill, reps, framing, bar, findings), model)
            summary = _merge_agent_output(findings, reply)
            result.update(evaluator="agent", model=model)
        except Exception:  # any provider failure must still leave the user with a result
            log.exception("Gemini assessment failed; using measurements only")
            result["notice"] = (
                "The AI coach was unavailable, so results come from the measurements and rulebook only."
            )
    for f in findings:
        f.pop("open_for_agent", None)
    result["priorities"] = _priorities(findings)
    result["overall_summary"] = summary or _plain_summary(findings, reps, bar)
    return result
