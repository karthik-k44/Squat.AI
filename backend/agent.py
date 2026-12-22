from __future__ import annotations

import json
import os
import re
from typing import Any

from skill_loader import get_criteria_by_id, load_skill

ALLOWED_STATUSES = {"meets_standard", "does_not_meet_standard", "cannot_assess"}


def is_llm_configured() -> bool:
    return bool(os.getenv("GEMINI_API_KEY", "").strip())


def _extract_json(text: str) -> dict[str, Any]:
    """Extract a JSON object from LLM text (handling optional markdown code fences)."""
    cleaned = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if m:
        cleaned = m.group(1)
    return json.loads(cleaned)


def _deterministic_assess(
    skill: dict[str, Any],
    reps: list[dict[str, Any]],
    framing_stats: dict[str, Any],
    bar_summary: dict[str, Any],
) -> dict[str, Any]:
    """
    Transparent, deterministic fallback evaluator grounded directly in skills/squat_standards.yaml.
    Runs when GEMINI_API_KEY is not configured or the LLM call fails.
    """
    criteria = skill.get("criteria", [])
    findings: list[dict[str, Any]] = []
    non_side_view = bool(framing_stats.get("likely_non_side_view", False))
    low_detection = float(framing_stats.get("detection_rate", 0.0)) < 0.6

    for rep in reps:
        rep_num = rep["rep_number"]
        ts = rep["bottom_time"]
        m = rep.get("metrics", {})
        valid = rep.get("valid_pose", False)

        for rule in criteria:
            rid = rule["id"]
            side_status = rule.get("side_view_status", "cannot_assess")
            base = {
                "rep_number": rep_num,
                "rule_id": rid,
                "rule_name": rule["name"],
                "source_section": rule["source_section"],
                "source_pages": rule.get("source_pages", ""),
                "side_view_status": side_status,
                "timestamp_sec": ts,
                "frame_idx": rep.get("bottom_idx"),
            }

            if side_status == "cannot_assess":
                findings.append(
                    {
                        **base,
                        "status": "cannot_assess",
                        "measurement": "N/A (not observable in side view)",
                        "explanation": rule.get("side_view_notes", "Requires a non-side camera angle."),
                        "actionable_feedback": rule.get("feedback_guidance", ""),
                        "uncertainty": "Side-view video cannot observe this criterion directly.",
                    }
                )
                continue

            if not valid or low_detection or non_side_view:
                reason = (
                    "Camera appears angled/non-side-view (shoulders spread wide in frame)."
                    if non_side_view
                    else "Pose detection confidence was insufficient to evaluate this rep reliably."
                )
                findings.append(
                    {
                        **base,
                        "status": "cannot_assess",
                        "measurement": "Tracking / framing gate triggered",
                        "explanation": reason,
                        "actionable_feedback": "Re-record from a steady ~90° side profile at hip height with full body visible.",
                        "uncertainty": reason,
                    }
                )
                continue

            # Assess individual rules conservatively using engineering heuristics clearly disclosed
            if rid == "depth_below_parallel":
                dy = m.get("bottom_hip_minus_knee_dy_norm")
                ang = m.get("bottom_thigh_angle_deg")
                vis = m.get("min_hip_knee_visibility", 0.0)
                if dy is None or vis < 0.45:
                    status = "cannot_assess"
                    expl = "Hip or knee visibility was too low at the bottom to judge depth."
                    unc = "Low pose visibility."
                elif abs(dy) < 0.015:
                    status = "cannot_assess"
                    expl = (
                        f"Hip crease proxy is nearly level with top-of-patella proxy (Δy={dy:+.3f}, thigh angle={ang:+.1f}°). "
                        "Because pose centers approximate clothing crease and patella top, borderline depth cannot be called confidently."
                    )
                    unc = "Borderline near parallel; joint-center proxy differs slightly from the document's crease/patella landmarks."
                elif dy > 0:
                    status = "meets_standard"
                    expl = f"Estimated hip crease proxy dropped below top-of-patella proxy (Δy={dy:+.3f}, thigh angle={ang:+.1f}°)."
                    unc = "Uses estimated joint-center proxies rather than exact shorts crease and patella edge."
                else:
                    status = "does_not_meet_standard"
                    expl = f"Estimated hip crease proxy remained above top-of-patella proxy (Δy={dy:+.3f}, thigh angle={ang:+.1f}°)."
                    unc = "Uses estimated joint-center proxies; verify visually against paused bottom frame."
                findings.append(
                    {
                        **base,
                        "status": status,
                        "measurement": f"Δy={dy:+.3f} (norm), thigh={ang:+.1f}°, vis={vis:.2f}" if dy is not None else "N/A",
                        "explanation": expl,
                        "actionable_feedback": rule["feedback_guidance"] if status != "meets_standard" else "Maintain full depth below parallel.",
                        "uncertainty": unc,
                    }
                )

            elif rid == "bar_path_vertical_midfoot":
                rng = m.get("bar_horizontal_range_ratio_of_foot")
                src = m.get("bar_tracking_source", "lost")
                fvis = m.get("foot_visibility", 0.0)
                if rng is None or "proxy" in src or src == "lost" or fvis < 0.4:
                    findings.append(
                        {
                            **base,
                            "status": "cannot_assess",
                            "measurement": f"source={src}, foot_vis={fvis:.2f}",
                            "explanation": "Direct barbell tracking or foot visibility was insufficient to measure bar drift over midfoot reliably.",
                            "actionable_feedback": "Ensure plates and full shoes are visible; click the barbell end on frame 0 to re-seed tracking.",
                            "uncertainty": "Bar position used shoulder fallback or foot was obscured.",
                        }
                    )
                else:
                    # Engineering heuristic ONLY (doc has no fixed numeric cutoff)
                    if rng <= 0.45:
                        status = "meets_standard"
                        expl = f"Bar path stayed relatively vertical (horizontal range ≈ {rng:.2f}× foot length)."
                    else:
                        status = "does_not_meet_standard"
                        expl = f"Noticeable horizontal bar travel detected (range ≈ {rng:.2f}× foot length away from vertical)."
                    findings.append(
                        {
                            **base,
                            "status": status,
                            "measurement": f"range={rng:.2f}× foot length (source={src})",
                            "explanation": expl,
                            "actionable_feedback": rule["feedback_guidance"] if status != "meets_standard" else "Keep the bar balanced directly over midfoot as weight increases.",
                            "uncertainty": "No fixed numeric cutoff exists in the reference document; 0.45× foot length is a disclosed app heuristic.",
                        }
                    )

            elif rid == "back_angle_torso_inclination":
                ang = m.get("bottom_back_angle_deg")
                vis = m.get("torso_visibility", 0.0)
                if ang is None or vis < 0.45:
                    status, expl = "cannot_assess", "Torso landmarks were insufficiently visible."
                elif 30.0 <= ang <= 62.0:
                    status = "meets_standard"
                    expl = f"Bottom back angle ({ang:.1f}°) is inclined reasonably relative to the floor (the reference notes ~45° descriptively)."
                elif ang > 62.0:
                    status = "does_not_meet_standard"
                    expl = f"Bottom back angle ({ang:.1f}°) is notably upright for a low-bar squat."
                else:
                    status = "does_not_meet_standard"
                    expl = f"Bottom back angle ({ang:.1f}°) is very horizontal (potential chest drop / forward collapse)."
                findings.append(
                    {
                        **base,
                        "status": status,
                        "measurement": f"bottom_back_angle={ang:.1f}°" if ang is not None else "N/A",
                        "explanation": expl,
                        "actionable_feedback": rule["feedback_guidance"],
                        "uncertainty": "The reference notes ~45° descriptively, not as a strict pass/fail cutoff. High-bar squats naturally use a more vertical torso.",
                    }
                )

            elif rid == "hip_drive_ascent":
                delta = m.get("early_ascent_back_angle_delta_deg")
                if delta is None:
                    status, expl = "cannot_assess", "Early ascent frames could not be measured."
                elif abs(delta) <= 12.0:
                    status = "meets_standard"
                    expl = f"Back angle stayed relatively steady in early ascent (Δ={delta:+.1f}°)."
                elif delta > 12.0:
                    status = "does_not_meet_standard"
                    expl = f"Torso became markedly more vertical right out of the bottom (Δ={delta:+.1f}°), suggesting early chest lift."
                else:
                    status = "does_not_meet_standard"
                    expl = f"Torso pitched more horizontal out of the bottom (Δ={delta:+.1f}°), suggesting hips rose ahead of the bar."
                findings.append(
                    {
                        **base,
                        "status": status,
                        "measurement": f"early_ascent_Δback={delta:+.1f}°" if delta is not None else "N/A",
                        "explanation": expl,
                        "actionable_feedback": rule["feedback_guidance"],
                        "uncertainty": "No numeric degree threshold is in the document; 12° is a disclosed app heuristic.",
                    }
                )

            elif rid == "continuous_turnaround_stretch_reflex":
                dwell = m.get("bottom_dwell_seconds")
                if dwell is None:
                    status, expl = "cannot_assess", "Bottom dwell time could not be computed."
                elif dwell <= 0.65:
                    status = "meets_standard"
                    expl = f"Continuous turnaround near the bottom (dwell ≈ {dwell:.2f}s)."
                else:
                    status = "does_not_meet_standard"
                    expl = f"Pause detected at the bottom (dwell ≈ {dwell:.2f}s), dissipating the stretch reflex."
                findings.append(
                    {
                        **base,
                        "status": status,
                        "measurement": f"bottom_dwell={dwell:.2f}s" if dwell is not None else "N/A",
                        "explanation": expl,
                        "actionable_feedback": rule["feedback_guidance"],
                        "uncertainty": "No pause duration threshold is stated in the document; 0.65s is a disclosed app heuristic.",
                    }
                )

            elif rid == "eye_gaze_neck_position":
                pitch = m.get("head_pitch_vs_torso_deg")
                hvis = m.get("head_landmark_visibility", 0.0)
                if pitch is None or hvis < 0.55:
                    status, expl = "cannot_assess", "Head/ear landmarks were obscured or low confidence."
                elif pitch > 18.0:
                    status = "does_not_meet_standard"
                    expl = f"Head appears tilted upward (nose-ear pitch ≈ {pitch:+.1f}°)."
                else:
                    status = "meets_standard"
                    expl = f"Head/neck profile appears neutral-to-downward (nose-ear pitch ≈ {pitch:+.1f}°)."
                findings.append(
                    {
                        **base,
                        "status": status,
                        "measurement": f"head_pitch={pitch:+.1f}°, vis={hvis:.2f}" if pitch is not None else "N/A",
                        "explanation": expl,
                        "actionable_feedback": rule["feedback_guidance"],
                        "uncertainty": "Eye gaze direction cannot be confirmed directly from head pose alone.",
                    }
                )

            elif rid == "heels_flat_foot_stability":
                hr = m.get("max_heel_rise_ratio_of_foot")
                fvis = m.get("foot_visibility", 0.0)
                if hr is None or fvis < 0.45:
                    status, expl = "cannot_assess", "Feet/heels were obscured or out of frame."
                elif hr <= 0.14:
                    status = "meets_standard"
                    expl = f"Heel stayed planted on the floor (max rise ≈ {hr:.2f}× foot length)."
                else:
                    status = "does_not_meet_standard"
                    expl = f"Heel appeared to lift off the floor (max rise ≈ {hr:.2f}× foot length)."
                findings.append(
                    {
                        **base,
                        "status": status,
                        "measurement": f"heel_rise={hr:.2f}× foot, vis={fvis:.2f}" if hr is not None else "N/A",
                        "explanation": expl,
                        "actionable_feedback": rule["feedback_guidance"],
                        "uncertainty": "Small pose jitter on shoes can cause minor apparent heel rise.",
                    }
                )

            elif rid == "knee_forward_travel":
                dx = m.get("bottom_knee_minus_toe_dx_ratio")
                fvis = m.get("foot_visibility", 0.0)
                if dx is None or fvis < 0.45:
                    status, expl = "cannot_assess", "Knee or toe visibility was insufficient."
                else:
                    status = "cannot_assess"
                    expl = (
                        f"Measured knee-to-toe horizontal offset is {dx:+.2f}× foot length. "
                        "The document describes this qualitatively ('just a little in front of your toes') without a pass/fail cutoff."
                    )
                findings.append(
                    {
                        **base,
                        "status": status,
                        "measurement": f"knee_minus_toe={dx:+.2f}× foot" if dx is not None else "N/A",
                        "explanation": expl,
                        "actionable_feedback": rule["feedback_guidance"],
                        "uncertainty": "Descriptive reference only — no hard threshold in the document.",
                    }
                )

            else:
                # bar_placement_low_bar, walkout_and_rack_safety default conservatively
                findings.append(
                    {
                        **base,
                        "status": "cannot_assess",
                        "measurement": "Requires clear unoccluded visual check",
                        "explanation": rule.get("side_view_notes", "Insufficient visual evidence in this clip."),
                        "actionable_feedback": rule.get("feedback_guidance", ""),
                        "uncertainty": "Automatically withheld rather than guessed.",
                    }
                )

    meets = sum(1 for f in findings if f["status"] == "meets_standard")
    fails = sum(1 for f in findings if f["status"] == "does_not_meet_standard")
    cant = sum(1 for f in findings if f["status"] == "cannot_assess")

    overall_summary = (
        f"Analyzed {len(reps)} rep(s) against {len(criteria)} rules from "
        f"'{skill.get('title', 'Squat Skill')}'. "
        f"Results: {meets} meets standard, {fails} does not meet standard, {cant} cannot assess."
    )
    if bar_summary.get("warning"):
        overall_summary += f" Note: {bar_summary['warning']}"

    return {
        "overall_summary": overall_summary,
        "findings": findings,
        "fallback_mode": True,
        "model_used": "deterministic-skill-evaluator (no GEMINI_API_KEY configured)",
    }


def _enforce_guardrails(
    result: dict[str, Any],
    skill: dict[str, Any],
    framing_stats: dict[str, Any],
    reps: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Hard-lock safety invariants so an LLM can NEVER invent certainty on rules
    marked `cannot_assess` for side view, output unknown statuses, or invert the
    coordinate sign of squat depth.
    """
    criteria_map = get_criteria_by_id(skill)
    rep_map = {r["rep_number"]: r for r in (reps or [])}
    non_side_view = bool(framing_stats.get("likely_non_side_view", False))
    sanitized: list[dict[str, Any]] = []

    for f in result.get("findings", []):
        if not isinstance(f, dict):
            continue
        rid = str(f.get("rule_id", ""))
        rule = criteria_map.get(rid)
        status = str(f.get("status", "cannot_assess"))
        if status not in ALLOWED_STATUSES:
            status = "cannot_assess"

        if rule:
            f["rule_name"] = rule["name"]
            f["source_section"] = rule["source_section"]
            f["source_pages"] = rule.get("source_pages", "")
            f["side_view_status"] = rule.get("side_view_status", "cannot_assess")
            if rule.get("side_view_status") == "cannot_assess":
                status = "cannot_assess"
                f["uncertainty"] = (
                    f.get("uncertainty")
                    or "Guardrail enforced: criterion cannot be assessed from a pure side-view video."
                )

        # Depth sign-consistency guardrail:
        # In screen coords (Y increases downward), bottom_hip_minus_knee_dy_norm > 0 means BELOW parallel.
        if rid == "depth_below_parallel":
            rep = rep_map.get(f.get("rep_number"))
            dy = (rep or {}).get("metrics", {}).get("bottom_hip_minus_knee_dy_norm") if rep else None
            vis = (rep or {}).get("metrics", {}).get("min_hip_knee_visibility", 1.0) if rep else 1.0
            if isinstance(dy, (int, float)):
                if vis is not None and vis < 0.45:
                    status = "cannot_assess"
                elif abs(dy) < 0.015 and status == "meets_standard":
                    status = "cannot_assess"
                    f["explanation"] = (
                        f"Hip crease proxy is nearly level with the knee proxy (Δy={dy:+.3f}, "
                        "negative means slightly above knee). Because pose centers are estimates, "
                        "this borderline rep cannot be marked as clearly below parallel."
                    )
                elif dy < -0.015 and status == "meets_standard":
                    status = "does_not_meet_standard"
                    f["explanation"] = (
                        f"Guardrail corrected inverted sign: hip crease proxy stayed above the "
                        f"knee/patella proxy at the bottom (Δy={dy:+.3f}; positive is below parallel)."
                    )

        if non_side_view and status != "cannot_assess":
            status = "cannot_assess"
            f["uncertainty"] = (
                "Guardrail enforced: camera appears angled away from a true side profile."
            )

        f["status"] = status
        sanitized.append(f)

    result["findings"] = sanitized
    return result


def assess_squat_video(
    reps: list[dict[str, Any]],
    framing_stats: dict[str, Any],
    bar_summary: dict[str, Any],
) -> dict[str, Any]:
    """
    Load skills/squat_standards.yaml fresh from disk and run the embedded assessment agent.
    Uses Gemini (`google-genai`) when GEMINI_API_KEY is set; otherwise runs a disclosed
    deterministic fallback grounded in the exact same YAML skill.
    """
    skill = load_skill()

    if not reps:
        return {
            "skill_id": skill.get("skill_id"),
            "skill_title": skill.get("title"),
            "overall_summary": (
                "No complete squat repetitions could be detected in this video. "
                "Ensure the lifter's full body is visible from a steady side view and "
                "that the clip includes at least one descent and ascent."
            ),
            "findings": [],
            "fallback_mode": True,
            "model_used": "none (no reps detected)",
            "side_view_limitations": [
                {
                    "id": c["id"],
                    "name": c["name"],
                    "source_section": c["source_section"],
                    "reason": c.get("side_view_notes", ""),
                }
                for c in skill.get("criteria", [])
                if c.get("side_view_status") == "cannot_assess"
            ],
        }

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model_name = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"

    if not api_key:
        out = _deterministic_assess(skill, reps, framing_stats, bar_summary)
        out = _enforce_guardrails(out, skill, framing_stats, reps)
    else:
        try:
            from google import genai  # type: ignore

            client = genai.Client(api_key=api_key)
            prompt = f"""You are an expert barbell squat form assessment agent.
You MUST evaluate the video evidence strictly using the provided SKILL RULES derived from Document_for_skill.pdf.
Do NOT invent numeric thresholds and present them as document rules.
If a rule is qualitative with no document number, state that explicitly in `uncertainty`.
If `side_view_status` is `cannot_assess`, OR framing/visibility/bar tracking is insufficient, return `cannot_assess`.

CRITICAL COORDINATE SIGN CONVENTIONS (screen Y increases DOWNWARD):
- `bottom_hip_minus_knee_dy_norm`:
  - POSITIVE (> 0) means the hip crease proxy is BELOW the top-of-patella proxy (BELOW parallel = meets depth).
  - NEGATIVE (< 0) means the hip crease proxy is ABOVE the top-of-patella proxy (ABOVE parallel = NOT deep enough).
  - If abs(value) < 0.015, it is borderline near parallel — prefer `cannot_assess` and explain the proxy uncertainty.
- `bottom_back_angle_deg`: acute angle of torso relative to the horizontal floor (90° = vertical, 45° = leaned forward).
- `bar_mean_offset_from_midfoot_ratio`: horizontal distance from midfoot in multiples of foot length (0 = centered over midfoot).
- `max_heel_rise_ratio_of_foot`: positive = heel lifted upward off floor relative to standing start.

STYLE REQUIREMENTS:
- Write `explanation`, `actionable_feedback`, and `uncertainty` in clean, plain consumer-friendly language.
- Do NOT mention figure numbers (like "Figure 2-13") or PDF meta-notes inside `explanation`, `actionable_feedback`, or `uncertainty`; the UI already shows the clean section citation separately.

SKILL RULES (YAML):
{json.dumps(skill, indent=2)}

FRAMING & TRACKING SUMMARY:
{json.dumps({"framing_stats": framing_stats, "bar_summary": bar_summary}, indent=2)}

MEASURED PER-REP EVIDENCE:
{json.dumps(reps, indent=2)}

Return ONLY valid JSON with this exact schema:
{{
  "overall_summary": "2-4 sentence consumer-friendly summary referencing total reps, key findings, and limitations.",
  "findings": [
    {{
      "rep_number": 1,
      "rule_id": "exact id from skill rules",
      "rule_name": "exact name from skill rules",
      "source_section": "exact source_section from skill rules",
      "source_pages": "exact source_pages from skill rules",
      "status": "meets_standard | does_not_meet_standard | cannot_assess",
      "timestamp_sec": 1.23,
      "frame_idx": 37,
      "measurement": "observed/estimated metric string with units or N/A",
      "explanation": "short plain-English evidence-based explanation",
      "actionable_feedback": "short actionable coaching cue grounded in the standard",
      "uncertainty": "concise note on any proxy, heuristic, or missing threshold"
    }}
  ]
}}"""
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config={"response_mime_type": "application/json", "temperature": 0.1},
            )
            parsed = _extract_json(response.text or "")
            parsed["fallback_mode"] = False
            parsed["model_used"] = model_name
            out = _enforce_guardrails(parsed, skill, framing_stats, reps)
        except Exception as exc:
            out = _deterministic_assess(skill, reps, framing_stats, bar_summary)
            out["model_used"] = "deterministic-skill-evaluator (fallback after LLM error)"
            out["llm_error"] = str(exc)
            out = _enforce_guardrails(out, skill, framing_stats, reps)

    out["skill_id"] = skill.get("skill_id")
    out["skill_title"] = skill.get("title")
    out["side_view_limitations"] = [
        {
            "id": c["id"],
            "name": c["name"],
            "source_section": c["source_section"],
            "reason": c.get("side_view_notes", ""),
        }
        for c in skill.get("criteria", [])
        if c.get("side_view_status") == "cannot_assess"
    ]
    return out
