# Squat.AI

Upload a side-view video of a barbell squat. Squat.AI draws your joints and the bar path on the video, finds each rep, and checks it against a rulebook taken from the supplied *Starting Strength* squat chapter. Every result shows the document section, a quote, the measurement and the moment in the video. If the video does not show enough, the result is "cannot assess", with the reason.

## Run it

You need Python 3.10 or newer (developed on 3.14) and Node.js 18 or newer.

```bash
# 1. Backend
cd backend
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # macOS/Linux: cp .env.example .env

# 2. Frontend
cd ../frontend
npm install

# 3. Start both from the project root
cd ..
npm start
```

Open **http://localhost:3000**. Set `PORT` to use another port.

The first analysis downloads the pose model (about 9 MB). Use `npm run dev` while editing backend code: it restarts the server on every change, which also clears current analyses.

### Settings (`backend/.env`)

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | none | Turns on the AI coach. Without it, results come from the measurements and rulebook only, and the app says so. |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini model name |
| `MAX_VIDEO_MB` | `150` | Upload size limit |
| `MAX_VIDEO_SECONDS` | `90` | Video length limit |
| `CORS_ORIGINS` | Vite dev server | Only needed when the frontend runs separately |

## How it works

```text
video -> joints (MediaPipe) -> bar (OpenCV) -> reps and measurements -> rulebook checks -> AI coach -> results
```

1. **Joints.** MediaPipe finds the joints about 15 times per second of video.
2. **Shots.** An edited video is split at its cuts, and each shot is measured on its own. Reps that are not filmed from the side are not judged.
3. **Bar.** In side views, OpenCV looks for a plate-sized circle that moves up and down with the lifter. If there is none, the app reports that no bar was found.
4. **Hidden joints.** Any joint behind the plate is marked as estimated, whatever confidence the pose model gives it.
5. **Measurements.** Hip height splits the video into reps. If nobody squats, the app says so. Each rep gets its depth, back angle, bar drift, pause, heel lift, head tilt and knee position.
6. **Rulebook checks.** Each measurement is compared with its rule. Values too close to a limit are "cannot assess".
7. **AI coach.** Gemini receives the rulebook and the measurements (not the video) and writes the summary, explanations and cues. It cannot change a measured result, and any text that contradicts one is discarded.

## Change a rule

Edit [`skills/squat_standards.yaml`](skills/squat_standards.yaml), then analyze a video again. No restart is needed. For example, lowering `pass_max` for `bar_path_vertical_midfoot` from `0.45` to `0.20` and `margin` to `0.05` changes the common sample's bar path from "cannot assess" to "does not meet standard".

- `document_standard` and `source_quote` hold what the document says.
- `evaluation` holds how the app checks it. Limits marked `app_setting` are this app's choice, because the document gives no number, and results say so.
- To change a verdict, edit `evaluation`. Editing only the text changes the coaching, not the result.
- A rule with `mode: not_measurable`, or with `side_view_status: cannot_assess`, is not judged. It is listed once under the results with the reason.
- A rule with `mode: agent` has no limit and is judged by Gemini. No rule uses this now, because its verdicts were inconsistent in testing.

## Project structure

```text
backend/app/
  main.py            app setup
  web.py             serves the built frontend
  config/            settings and paths
  common/            shared errors
  modules/
    jobs/            upload, progress and results (router, service, store, schemas)
    analysis/        pipeline, video, pose_tracker, bar_tracker, kinematics
    assessment/      rulebook checks and AI coach
    skill/           loads and validates the rulebook
    system/          health check
frontend/src/
  App.tsx            page layout and tabs
  components/        shared components
  services/http.ts   shared request and error handling
  features/
    analysis/        page, components, hooks, services, types
    rulebook/        page, services, types
skills/              the rulebook
scripts/dev.mjs      builds the frontend and starts the server
```

## API

| Endpoint | Purpose |
|---|---|
| `POST /api/upload` | Upload and check a video |
| `POST /api/jobs/{id}/analyze` | Start analysis; optional `{"bar_seed": {"x": 0.5, "y": 0.4}}` marks the bar |
| `GET /api/jobs/{id}` | Progress, error or full result |
| `GET /api/jobs/{id}/video`, `/preview` | The video and its first frame |
| `GET /api/skill`, `/api/skill/raw` | The rulebook |
| `GET /api/health` | Status and upload limits |

Known limits and test evidence are in [BUILD_NOTE.md](BUILD_NOTE.md).
