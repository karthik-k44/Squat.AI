# Squat.AI — Document-Grounded Barbell Squat Analyzer

Consumer-facing web prototype that accepts a **side-view barbell squat video**, tracks visible body landmarks and the barbell path, segments repetitions, and produces **structured, source-cited feedback** grounded strictly in the supplied reference document (*Starting Strength* squat chapter excerpt, `Document_for_skill.pdf`, reference pages 1–35 / combined PDF pages 4–38).

## Architecture

```text
Squat.AI/
├── skills/
│   └── squat_standards.yaml   # Reusable, inspectable, live-editable rulebook
├── backend/
│   ├── main.py                # FastAPI server (/api/upload, /api/jobs, /api/analyze, /api/skill)
│   ├── skill_loader.py        # Loads skills/squat_standards.yaml dynamically on every run
│   ├── video_processor.py     # Video validation, metadata extraction, frame reading
│   ├── pose_tracker.py        # MediaPipe Pose tracking with observed vs estimated flags
│   ├── bar_tracker.py         # OpenCV barbell/plate tracker (auto + optional user click seed)
│   ├── kinematics.py          # Smoothing, rep segmentation, bottom detection, metrics & gates
│   ├── agent.py               # Gemini-powered assessment agent + deterministic guardrails
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   └── src/
│       ├── App.tsx            # Full Upload -> Progress -> Annotated Player -> Findings -> Skill flow
│       ├── types.ts
│       └── components/
│           ├── UploadPanel.tsx
│           ├── VideoOverlay.tsx
│           ├── RepTimeline.tsx
│           ├── FindingsList.tsx
│           └── SkillViewer.tsx
├── README.md
└── BUILD_NOTE.md
```

## Key Design Principles

- **Skill separated from code**: Editing `skills/squat_standards.yaml` changes what the agent evaluates on the next analysis run — no code edits or rebuild required.
- **No invented document thresholds**: Qualitative document rules (e.g., bar verticality over midfoot, back angle relative to low-bar placement) are never disguised as hard numeric rules from the PDF. Any app-level numeric helper used for tracking or flagging is labeled explicitly as an engineering heuristic.
- **Observed vs. Estimated transparency**:
  - *Observed (model-detected)*: MediaPipe joint centers (hip, knee, ankle, heel, toe, shoulder, ear, nose) and user-seeded or high-confidence tracked bar/plate centers.
  - *Estimated (derived proxy)*: Shorts-crease apex (hip crease proxy), top-of-patella proxy, midfoot point (midpoint between heel and foot index), torso plane line, and shoulder-fallback bar position when occluded.
- **Honest `cannot_assess` handling**: Front/rear-view rules (stance width, toe-out angle, knees shoved out / valgus, grip width, wrist alignment) and unobservable factors (load %1RM, breath hold) are hard-locked to `cannot_assess` by backend code guards even if an LLM tries to speculate.

## Quick Setup

### 1. Backend

> **Python note**: `mediapipe` prebuilt wheels typically target **Python 3.10–3.12**. If your default `python` is 3.14 and `pip install mediapipe` fails, create the virtualenv with Python 3.11 or 3.12 (e.g., `py -3.11 -m venv .venv`).

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
# Edit .env and add your GEMINI_API_KEY (optional: rule-based fallback runs without it and discloses it)
uvicorn main:app --reload --port 8000
```

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 (Vite proxies `/api` requests to `http://localhost:8000`).

## Environment Variables (`backend/.env`)

| Variable | Required | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | Optional (recommended) | Enables the embedded Gemini assessment agent (`agent.py`). If omitted, the app runs a disclosed deterministic fallback grounded in `skills/squat_standards.yaml`. |
| `GEMINI_MODEL` | Optional | Defaults to `gemini-3.5-flash-lite`. |
| `MAX_VIDEO_MB` | Optional | Upload size limit in MB (default: `150`). |
| `MAX_VIDEO_SECONDS` | Optional | Video duration limit in seconds (default: `90`). |
| `CORS_ORIGINS` | Optional | Comma-separated allowed origins (default: `http://localhost:5173,http://127.0.0.1:5173`). |

## API Endpoints

- `GET /api/health` — Service health and capability status (MediaPipe, LLM key configured).
- `GET /api/skill` — Returns the parsed `skills/squat_standards.yaml` directly from disk.
- `GET /api/skill/raw` — Returns the raw YAML text for inspection.
- `POST /api/upload` — Uploads a squat video, validates format/duration/resolution, extracts frame 0 preview.
- `POST /api/jobs/{job_id}/analyze` — Runs pose tracking, barbell tracking (with optional `{ bar_seed: { x, y } }` in normalized coords), rep segmentation, and skill-grounded assessment.
- `GET /api/jobs/{job_id}` — Returns job progress, error details, or full analysis payload (frames, reps, metrics, findings).
- `GET /api/jobs/{job_id}/video` — Streams the uploaded video for synchronized playback.
- `GET /api/jobs/{job_id}/preview` — Returns frame 0 JPEG for optional barbell click-to-seed.

## Disclosures & Limitations

- **Barbell tracking**: Uses OpenCV Hough circle / plate detection + Lucas-Kanade optical flow seeded near the upper back. If auto-detection fails or plates are occluded, the user can click the barbell end on frame 0 to re-run, or the tracker falls back to a clearly marked **estimated shoulder proxy**.
- **Exact document anatomy vs. pose keypoints**: The reference PDF defines squat depth using the *apex of the crease of the shorts* and the *top of the patella*. MediaPipe outputs joint *centers*. Findings near parallel explicitly include this uncertainty.
- **No-API-key fallback**: When `GEMINI_API_KEY` is not set, `agent.py` uses a deterministic rule evaluator reading the exact same `skills/squat_standards.yaml` file and flags the report as `fallback_mode: true` in the UI.
- **Common sample video**: The YouTube hyperlink was omitted when the PDF text was pasted; download the video locally (e.g., MP4) and upload it through the UI to verify.
