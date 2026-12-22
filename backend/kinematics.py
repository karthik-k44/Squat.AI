from __future__ import annotations

import math
from typing import Any

import numpy as np


def _ema(values: list[float | None], alpha: float = 0.35) -> list[float | None]:
    out: list[float | None] = []
    prev: float | None = None
    for v in values:
        if v is None:
            out.append(prev)
            continue
        prev = v if prev is None else (alpha * v + (1.0 - alpha) * prev)
        out.append(prev)
    return out


def _angle_from_horizontal_deg(p1: dict[str, Any], p2: dict[str, Any], aspect_ratio: float) -> float:
    """
    Compute the acute angle (0-90 deg) of vector p1->p2 relative to the horizontal floor.
    Scales x by aspect_ratio so normalized coordinates preserve true geometric angle.
    """
    dx = (p2["x"] - p1["x"]) * aspect_ratio
    dy = p1["y"] - p2["y"]  # invert screen Y so upward is positive
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return 0.0
    ang = abs(math.degrees(math.atan2(abs(dy), abs(dx))))
    return round(min(90.0, ang), 1)


def _joint_angle_deg(
    a: dict[str, Any], b: dict[str, Any], c: dict[str, Any], aspect_ratio: float
) -> float:
    """Interior angle ABC in degrees."""
    v1 = np.array([(a["x"] - b["x"]) * aspect_ratio, a["y"] - b["y"]], dtype=np.float64)
    v2 = np.array([(c["x"] - b["x"]) * aspect_ratio, c["y"] - b["y"]], dtype=np.float64)
    n1, n2 = float(np.linalg.norm(v1)), float(np.linalg.norm(v2))
    if n1 < 1e-6 or n2 < 1e-6:
        return 0.0
    cos_t = float(np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0))
    return round(math.degrees(math.acos(cos_t)), 1)


def _head_pitch_vs_torso_deg(
    shoulder: dict[str, Any],
    hip: dict[str, Any],
    ear: dict[str, Any],
    nose: dict[str, Any],
    aspect_ratio: float,
) -> float:
    """
    Estimate head tilt angle relative to the horizontal floor (positive = nose higher than ear).
    Used strictly as an estimated proxy for eye gaze direction.
    """
    # Facing direction: left-facing vs right-facing from nose relative to ear
    dx = (nose["x"] - ear["x"]) * aspect_ratio
    dy = ear["y"] - nose["y"]  # positive when nose is higher than ear (looking up)
    if abs(dx) < 1e-5:
        return 0.0
    return round(math.degrees(math.atan2(dy, abs(dx))), 1)


def segment_reps(
    pose_frames: list[dict[str, Any]],
    fps_effective: float,
) -> list[dict[str, Any]]:
    """
    Segment squat repetitions from vertical hip displacement.
    In screen coords, Y increases downward, so standing = low Y, bottom = high Y (local max).
    """
    raw_hip_y: list[float | None] = []
    for pf in pose_frames:
        lms = pf.get("landmarks")
        if lms and lms["hip"]["visibility"] >= 0.35:
            raw_hip_y.append(float(lms["hip"]["y"]))
        else:
            raw_hip_y.append(None)

    smooth_y = _ema(raw_hip_y, alpha=0.30)
    valid = [v for v in smooth_y if v is not None]
    if len(valid) < 8:
        return []

    standing_y = float(np.percentile(valid, 15))
    deepest_y = float(np.percentile(valid, 98))
    total_rom = deepest_y - standing_y

    # Heuristic guard: if total hip vertical travel is tiny, there is likely no squat in the clip.
    if total_rom < 0.08:
        return []

    enter_thresh = standing_y + 0.20 * total_rom
    deep_thresh = standing_y + 0.55 * total_rom
    exit_thresh = standing_y + 0.22 * total_rom
    min_rep_frames = max(6, int(0.8 * fps_effective))

    reps: list[dict[str, Any]] = []
    in_rep = False
    start_i = 0
    reached_deep = False
    peak_i = 0
    peak_y = -1.0

    for i, y in enumerate(smooth_y):
        if y is None:
            continue
        if not in_rep:
            if y > enter_thresh:
                in_rep = True
                start_i = max(0, i - int(0.25 * fps_effective))
                reached_deep = False
                peak_i = i
                peak_y = y
        else:
            if y > peak_y:
                peak_y = y
                peak_i = i
            if y >= deep_thresh:
                reached_deep = True
            if reached_deep and y < exit_thresh and (i - start_i) >= min_rep_frames:
                reps.append(
                    {
                        "rep_number": len(reps) + 1,
                        "start_idx": start_i,
                        "bottom_idx": peak_i,
                        "end_idx": i,
                    }
                )
                in_rep = False
                reached_deep = False

    # Handle trailing rep if video ends right before full lockout
    if in_rep and reached_deep and (len(smooth_y) - 1 - start_i) >= min_rep_frames:
        reps.append(
            {
                "rep_number": len(reps) + 1,
                "start_idx": start_i,
                "bottom_idx": peak_i,
                "end_idx": len(smooth_y) - 1,
            }
        )

    return reps


def compute_rep_metrics(
    rep_def: dict[str, Any],
    pose_frames: list[dict[str, Any]],
    bar_points: list[dict[str, Any]],
    aspect_ratio: float,
    fps_effective: float,
) -> dict[str, Any]:
    s_i = rep_def["start_idx"]
    b_i = rep_def["bottom_idx"]
    e_i = rep_def["end_idx"]

    b_frame = pose_frames[b_i]
    s_frame = pose_frames[s_i]
    e_frame = pose_frames[e_i]
    b_lms = b_frame.get("landmarks") or {}
    b_prx = b_frame.get("proxies") or {}
    s_lms = s_frame.get("landmarks") or {}

    if not b_lms or not b_prx:
        return {
            "rep_number": rep_def["rep_number"],
            "start_time": s_frame["timestamp"],
            "bottom_time": b_frame["timestamp"],
            "end_time": e_frame["timestamp"],
            "bottom_frame_idx": b_frame["frame_idx"],
            "valid_pose": False,
            "warnings": ["Pose landmarks were not detected reliably at the bottom of this rep."],
        }

    # Foot length in normalized horizontal units (for scale-invariant ratios)
    heel = b_lms["heel"]
    toe = b_lms["foot_index"]
    foot_len = max(0.03, abs(toe["x"] - heel["x"]))
    facing_sign = 1.0 if toe["x"] >= heel["x"] else -1.0  # +1 facing right, -1 facing left

    # 1. Squat depth (hip crease proxy vs top-of-patella proxy)
    # In screen coords, Y increases downward => positive (hip_crease_y - patella_top_y) = BELOW parallel.
    hip_crease = b_prx["hip_crease_proxy"]
    patella_top = b_prx["patella_top_proxy"]
    depth_dy_norm = round(float(hip_crease["y"] - patella_top["y"]), 4)
    # Also compute observed center-to-center delta for transparency
    raw_hip_knee_dy = round(float(b_lms["hip"]["y"] - b_lms["knee"]["y"]), 4)
    thigh_angle_deg = round(
        math.degrees(
            math.atan2(
                (b_lms["hip"]["y"] - b_lms["knee"]["y"]),
                max(1e-5, abs(b_lms["knee"]["x"] - b_lms["hip"]["x"]) * aspect_ratio),
            )
        ),
        1,
    )  # positive => hip lower than knee (below parallel)

    # 2. Back angle (torso plane relative to horizontal floor)
    bottom_back_angle = _angle_from_horizontal_deg(b_lms["hip"], b_lms["shoulder"], aspect_ratio)

    # Early ascent frame (~0.35s after bottom, clamped inside rep)
    early_i = min(e_i, b_i + max(2, int(0.35 * fps_effective)))
    early_lms = pose_frames[early_i].get("landmarks")
    early_back_angle = (
        _angle_from_horizontal_deg(early_lms["hip"], early_lms["shoulder"], aspect_ratio)
        if early_lms
        else bottom_back_angle
    )
    early_ascent_back_delta = round(early_back_angle - bottom_back_angle, 1)

    hip_rise = (b_lms["hip"]["y"] - early_lms["hip"]["y"]) if early_lms else 0.0
    sh_rise = (b_lms["shoulder"]["y"] - early_lms["shoulder"]["y"]) if early_lms else 0.0
    hip_vs_shoulder_rise_ratio = round(hip_rise / max(1e-4, abs(sh_rise)), 2) if early_lms and sh_rise > 0.005 else None

    # 3. Knee & Hip interior angles at bottom
    bottom_knee_angle = _joint_angle_deg(b_lms["hip"], b_lms["knee"], b_lms["ankle"], aspect_ratio)
    bottom_hip_angle = _joint_angle_deg(b_lms["shoulder"], b_lms["hip"], b_lms["knee"], aspect_ratio)

    # 4. Bar path & midfoot balance across the rep
    midfoot_x = b_prx["midfoot_proxy"]["x"]
    rep_bar = [bp for bp in bar_points[s_i : e_i + 1] if bp.get("x") is not None]
    if rep_bar:
        xs = [float(bp["x"]) for bp in rep_bar]
        bar_h_range = max(xs) - min(xs)
        bar_h_range_ratio = round(bar_h_range / foot_len, 2)
        offsets_from_mid = [(float(bp["x"]) - midfoot_x) * facing_sign / foot_len for bp in rep_bar]
        bar_mean_offset_ratio = round(float(np.mean(offsets_from_mid)), 2)
        bar_max_abs_offset_ratio = round(float(np.max(np.abs(offsets_from_mid))), 2)
        bar_bottom_offset_ratio = round(
            ((bar_points[b_i]["x"] or midfoot_x) - midfoot_x) * facing_sign / foot_len, 2
        )
        ascent_xs = [float(bp["x"]) for bp in bar_points[b_i : e_i + 1] if bp.get("x") is not None]
        bar_forward_ascent = (
            round((ascent_xs[min(len(ascent_xs) - 1, max(1, len(ascent_xs) // 3))] - ascent_xs[0]) * facing_sign / foot_len, 2)
            if len(ascent_xs) >= 2
            else 0.0
        )
        proxy_count = sum(1 for bp in rep_bar if "proxy" in str(bp.get("source", "")))
        bar_source = "estimated_shoulder_proxy" if proxy_count > len(rep_bar) * 0.5 else rep_bar[0].get("source", "tracked")
        bar_conf = round(float(np.mean([bp.get("confidence", 0.0) for bp in rep_bar])), 3)
        bar_to_shoulder_dy_ratio = round(
            ((bar_points[b_i]["y"] or b_lms["shoulder"]["y"]) - b_lms["shoulder"]["y"]) / max(0.05, abs(b_lms["hip"]["y"] - b_lms["shoulder"]["y"])),
            3,
        )
    else:
        bar_h_range_ratio = None
        bar_mean_offset_ratio = None
        bar_max_abs_offset_ratio = None
        bar_bottom_offset_ratio = None
        bar_forward_ascent = None
        bar_source = "lost"
        bar_conf = 0.0
        bar_to_shoulder_dy_ratio = None

    # 5. Bottom dwell time (frames within 4% of max rep hip depth)
    rep_hip_ys = [
        float(pf["landmarks"]["hip"]["y"])
        for pf in pose_frames[s_i : e_i + 1]
        if pf.get("landmarks")
    ]
    bottom_y = float(b_lms["hip"]["y"])
    stand_y = float(min(rep_hip_ys)) if rep_hip_ys else bottom_y
    rep_rom = max(0.05, bottom_y - stand_y)
    dwell_frames = sum(1 for y in rep_hip_ys if (bottom_y - y) <= 0.05 * rep_rom)
    bottom_dwell_sec = round(dwell_frames / max(1.0, fps_effective), 2)

    # 6. Head pitch / gaze proxy
    head_pitch = _head_pitch_vs_torso_deg(
        b_lms["shoulder"], b_lms["hip"], b_lms["ear"], b_lms["nose"], aspect_ratio
    )
    head_vis = round(min(b_lms["ear"]["visibility"], b_lms["nose"]["visibility"]), 3)

    # 7. Heel stability (max upward lift of heel relative to standing start)
    start_heel_y = float(s_lms["heel"]["y"]) if s_lms else float(heel["y"])
    rep_heel_ys = [
        float(pf["landmarks"]["heel"]["y"])
        for pf in pose_frames[s_i : e_i + 1]
        if pf.get("landmarks") and pf["landmarks"]["heel"]["visibility"] >= 0.35
    ]
    min_heel_y = float(min(rep_heel_ys)) if rep_heel_ys else start_heel_y
    # Positive => heel lifted upward off floor relative to start
    max_heel_rise_ratio = round(max(0.0, (start_heel_y - min_heel_y) / foot_len), 2)

    # 8. Knee forward travel relative to toe at bottom (positive => knee past toe)
    knee_minus_toe_dx_ratio = round(((b_lms["knee"]["x"] - toe["x"]) * facing_sign) / foot_len, 2)

    # Visibility summaries
    hip_vis = b_lms["hip"]["visibility"]
    knee_vis = b_lms["knee"]["visibility"]
    sh_vis = b_lms["shoulder"]["visibility"]
    foot_vis = round(min(heel["visibility"], toe["visibility"]), 3)

    warnings: list[str] = []
    if min(hip_vis, knee_vis) < 0.5:
        warnings.append("Low hip or knee landmark visibility at the bottom of this rep.")
    if abs(depth_dy_norm) < 0.025:
        warnings.append("Depth is borderline near parallel; hip crease/patella proxies are estimated from joint centers.")
    if "proxy" in bar_source:
        warnings.append("Barbell tracking fell back to an estimated shoulder proxy for this rep.")
    if foot_vis < 0.45:
        warnings.append("Foot landmarks (heel/toe) have low visibility; midfoot balance and heel lift are uncertain.")

    return {
        "rep_number": rep_def["rep_number"],
        "start_idx": s_frame["frame_idx"],
        "bottom_idx": b_frame["frame_idx"],
        "end_idx": e_frame["frame_idx"],
        "start_time": s_frame["timestamp"],
        "bottom_time": b_frame["timestamp"],
        "end_time": e_frame["timestamp"],
        "duration_sec": round(e_frame["timestamp"] - s_frame["timestamp"], 2),
        "valid_pose": True,
        "metrics": {
            "bottom_hip_minus_knee_dy_norm": depth_dy_norm,
            "bottom_raw_hip_center_minus_knee_center_dy": raw_hip_knee_dy,
            "bottom_thigh_angle_deg": thigh_angle_deg,
            "bottom_back_angle_deg": bottom_back_angle,
            "early_ascent_back_angle_delta_deg": early_ascent_back_delta,
            "early_ascent_hip_vs_shoulder_rise_ratio": hip_vs_shoulder_rise_ratio,
            "bottom_knee_angle_deg": bottom_knee_angle,
            "bottom_hip_angle_deg": bottom_hip_angle,
            "bar_horizontal_range_ratio_of_foot": bar_h_range_ratio,
            "bar_mean_offset_from_midfoot_ratio": bar_mean_offset_ratio,
            "bar_max_abs_offset_ratio": bar_max_abs_offset_ratio,
            "bar_bottom_offset_from_midfoot_ratio": bar_bottom_offset_ratio,
            "bar_forward_drift_on_ascent_ratio": bar_forward_ascent,
            "bar_to_shoulder_vertical_offset_ratio": bar_to_shoulder_dy_ratio,
            "bar_tracking_source": bar_source,
            "bar_tracking_confidence": bar_conf,
            "bottom_dwell_seconds": bottom_dwell_sec,
            "head_pitch_vs_torso_deg": head_pitch,
            "max_heel_rise_ratio_of_foot": max_heel_rise_ratio,
            "bottom_knee_minus_toe_dx_ratio": knee_minus_toe_dx_ratio,
            "min_hip_knee_visibility": round(min(hip_vis, knee_vis), 3),
            "torso_visibility": round(min(hip_vis, sh_vis), 3),
            "head_landmark_visibility": head_vis,
            "foot_visibility": foot_vis,
        },
        "warnings": warnings,
    }


def analyze_kinematics(
    pose_frames: list[dict[str, Any]],
    bar_points: list[dict[str, Any]],
    aspect_ratio: float,
    fps_effective: float,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    raw_reps = segment_reps(pose_frames, fps_effective)
    rep_metrics = [
        compute_rep_metrics(r, pose_frames, bar_points, aspect_ratio, fps_effective)
        for r in raw_reps
    ]

    summary = {
        "rep_count": len(rep_metrics),
        "clip_includes_walkout": False,  # Conservative default; updated if user/detector verifies
    }
    return rep_metrics, summary
