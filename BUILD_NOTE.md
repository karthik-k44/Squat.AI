# Build Note — Squat.AI

## Summary
- **Goal**: Build a consumer-facing side-view barbell squat analyzer driven by a separate, reusable skill derived from `Document_for_skill.pdf` (*Starting Strength* squat chapter, reference pages 1–35 / combined PDF pages 4–38).
- **Time Box**: Target 4–6 hours. *(Update with your actual time spent after local testing & sample video verification.)*

## Architecture & Key Choices
- **Frontend (`frontend/`)**: React + Vite + TypeScript + Tailwind CSS.
  - Uses HTML5 `<video>` with a synchronized `<canvas>` overlay (`requestAnimationFrame`) rather than burning slow server-side annotated MP4s. This enables instant playback, toggleable evidence layers (skeleton, depth plane, midfoot plumb line, bar path), and crisp visual distinction between **observed** and **estimated** markers.
- **Backend (`backend/`)**: Python + FastAPI + OpenCV + MediaPipe Pose + Gemini API (`google-genai`).
  - Deterministic Python computes all kinematics (smoothing, rep segmentation, bottom detection, angles, bar drift, dwell time, visibility/framing gates).
  - Embedded AI agent reads `skills/squat_standards.yaml` at runtime + structured per-rep evidence JSON and returns schema-validated findings.
  - Code-level guardrails prevent the LLM from overriding `cannot_assess` rules (front-view criteria, occluded/low-confidence frames).
- **Reusable Skill (`skills/squat_standards.yaml`)**:
  - Strictly grounded in the supplied document sections & figures.
  - Explicitly separates `assessable`, `partial`, and `cannot_assess` rules for side-view video.
  - Flags which rules lack numeric thresholds in the source document so engineering heuristics are never presented as document rules.

## Approximate Costs (Estimate)
- **Local CV (MediaPipe + OpenCV)**: \$0 per video (runs locally on CPU).
- **LLM Assessment (Gemini 2.5 Flash)**: ~2,000–5,000 input tokens + ~1,000–2,000 output tokens per video (fraction of a cent per analysis; exact cost depends on rep count and provider pricing).

## Known Limitations
1. **Page-number verification**: Reference text pasted into the project didn't include page-break markers, so citations use exact section names and figure numbers with a `page_ref_note` reminding you to verify exact pages 1–35 against `Document_for_skill.pdf`.
2. **MediaPipe Python compatibility**: Prebuilt `mediapipe` wheels generally target Python 3.10–3.12 (not yet every minor release of 3.14).
3. **Barbell occlusion & lighting**: Optical flow + circle detection can lose lock on dark-on-dark plates, motion blur, or racks blocking the plate. Click-to-seed fallback mitigates initialization errors.
4. **Depth proxy**: Joint centers ≠ shorts-crease apex / patella top; borderline reps near parallel should be flagged as uncertain rather than overconfidently passed or failed.

## Verification Checklist (Complete After Running Locally)
- [ ] Common sample video uploaded and analyzed end-to-end
- [ ] Landmark placement & bar path verified against frames at top, descent, bottom, and lockout
- [ ] Second difficult/unsuitable video tested (e.g., cut-off feet, diagonal/front angle, or occluded bar)
- [ ] Live rule edit test: edit a rule in `skills/squat_standards.yaml`, re-run analysis, confirm findings update
- [ ] Document actual time spent and one meaningful AI mistake caught & fixed
