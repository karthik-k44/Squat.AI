import React, { useEffect, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BookOpen,
  Crosshair,
  Loader2,
  Play,
  RotateCcw,
  Upload,
} from "lucide-react";
import { UploadPanel } from "./components/UploadPanel";
import { VideoOverlay } from "./components/VideoOverlay";
import { RepTimeline } from "./components/RepTimeline";
import { FindingsList } from "./components/FindingsList";
import { SkillViewer } from "./components/SkillViewer";
import type { JobState } from "./types";

export default function App() {
  const [tab, setTab] = useState<"analyze" | "skill">("analyze");
  const [job, setJob] = useState<JobState | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [barSeed, setBarSeed] = useState<{ x: number; y: number } | null>(null);
  const [selectedRep, setSelectedRep] = useState<number | "all">("all");
  const [limits, setLimits] = useState({
    max_video_mb: 150,
    max_video_seconds: 90,
    supported_formats: [".mp4", ".mov", ".webm", ".avi", ".m4v"],
  });
  const [backendInfo, setBackendInfo] = useState<{
    mediapipe_available: boolean;
    llm_configured: boolean;
  } | null>(null);

  const videoRef = useRef<HTMLVideoElement>(null);

  useEffect(() => {
    fetch("/api/health")
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!data) return;
        if (data.limits) setLimits(data.limits);
        setBackendInfo({
          mediapipe_available: Boolean(data.mediapipe_available),
          llm_configured: Boolean(data.llm_configured),
        });
      })
      .catch(() => {});
  }, []);

  // Poll job while processing
  useEffect(() => {
    if (!job || job.status !== "processing") return;
    const timer = window.setInterval(async () => {
      try {
        const res = await fetch(`/api/jobs/${job.job_id}`);
        if (!res.ok) return;
        const next: JobState = await res.json();
        setJob(next);
      } catch {
        // transient polling error ignored
      }
    }, 800);
    return () => window.clearInterval(timer);
  }, [job?.job_id, job?.status]);

  const handleFileSelected = (file: File) => {
    setUploadError(null);
    setUploading(true);
    setUploadProgress(0);
    setBarSeed(null);
    setSelectedRep("all");

    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/upload");
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) {
        setUploadProgress(Math.round((e.loaded / e.total) * 100));
      }
    };
    xhr.onload = () => {
      setUploading(false);
      if (xhr.status >= 200 && xhr.status < 300) {
        const data = JSON.parse(xhr.responseText);
        setJob({
          ...data,
          progress: 5,
          stage: "Uploaded. Click the barbell end on frame 0 if you want to seed tracking manually, then click Analyze.",
          error: null,
          result: null,
        });
      } else {
        try {
          const err = JSON.parse(xhr.responseText);
          setUploadError(err.detail || "Upload failed.");
        } catch {
          setUploadError(`Upload failed (HTTP ${xhr.status}).`);
        }
      }
    };
    xhr.onerror = () => {
      setUploading(false);
      setUploadError("Could not reach the backend API. Make sure FastAPI is running on port 8000.");
    };

    const form = new FormData();
    form.append("file", file);
    xhr.send(form);
  };

  const handleStartAnalysis = async () => {
    if (!job) return;
    setJob({ ...job, status: "processing", progress: 8, stage: "Starting analysis...", error: null });
    const res = await fetch(`/api/jobs/${job.job_id}/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ bar_seed: barSeed }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "Failed to start analysis." }));
      setJob({ ...job, status: "failed", error: err.detail });
    }
  };

  const handleSeek = (timeSec: number) => {
    const v = videoRef.current;
    if (!v) return;
    v.currentTime = Math.max(0, timeSec);
    v.pause();
  };

  const handlePreviewClick = (e: React.MouseEvent<HTMLImageElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = (e.clientX - rect.left) / rect.width;
    const y = (e.clientY - rect.top) / rect.height;
    setBarSeed({
      x: Math.max(0, Math.min(1, x)),
      y: Math.max(0, Math.min(1, y)),
    });
  };

  const resetAll = () => {
    setJob(null);
    setBarSeed(null);
    setSelectedRep("all");
    setUploadError(null);
  };

  const counts = job?.result
    ? job.result.assessment.findings.reduce(
        (acc, f) => {
          acc[f.status] = (acc[f.status] || 0) + 1;
          return acc;
        },
        {} as Record<string, number>
      )
    : {};

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/* Top Navbar */}
      <header className="sticky top-0 z-20 border-b border-slate-800 bg-slate-950/90 backdrop-blur">
        <div className="mx-auto flex w-full max-w-[1680px] items-center justify-between px-4 py-3 sm:px-6 lg:px-8">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-500 text-slate-950 font-black">
              S
            </div>
            <div>
              <span className="text-sm font-bold tracking-tight text-white">Squat.AI</span>
              <span className="ml-2 hidden text-xs text-slate-400 sm:inline">
                Document-Grounded Side-View Analyzer
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setTab("analyze")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                tab === "analyze"
                  ? "bg-slate-200 text-slate-950"
                  : "text-slate-300 hover:bg-slate-800"
              }`}
            >
              <Activity className="h-3.5 w-3.5" /> Analyzer
            </button>
            <button
              onClick={() => setTab("skill")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                tab === "skill"
                  ? "bg-slate-200 text-slate-950"
                  : "text-slate-300 hover:bg-slate-800"
              }`}
            >
              <BookOpen className="h-3.5 w-3.5" /> Agent Skill
            </button>
            {job && (
              <button
                onClick={resetAll}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-800"
              >
                <Upload className="h-3.5 w-3.5" /> New Video
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-[1680px] px-4 py-6 sm:px-6 lg:px-8">
        {backendInfo && !backendInfo.mediapipe_available && tab === "analyze" && (
          <div className="mx-auto mb-6 flex max-w-4xl items-start gap-3 rounded-xl border border-amber-500/40 bg-amber-950/30 p-4 text-xs text-amber-200">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            <div>
              <strong>MediaPipe Pose not detected in backend environment.</strong> Install backend
              dependencies with Python 3.10–3.12 (see README.md) before running video analysis.
            </div>
          </div>
        )}

        {tab === "skill" ? (
          <SkillViewer />
        ) : !job ? (
          <UploadPanel
            uploading={uploading}
            uploadProgress={uploadProgress}
            error={uploadError}
            limits={limits}
            onFileSelected={handleFileSelected}
          />
        ) : job.status === "uploaded" ? (
          <div className="grid items-start gap-6 lg:grid-cols-12">
            {/* Left column: Compact clickable frame-0 preview */}
            <div className="lg:col-span-7">
              <div className="relative overflow-hidden rounded-2xl border border-slate-800 bg-black">
                <img
                  src={job.preview_url}
                  alt="Video first frame preview"
                  onClick={handlePreviewClick}
                  className="mx-auto block max-h-[calc(100vh-140px)] w-full cursor-crosshair object-contain"
                />
                {barSeed && (
                  <div
                    className="pointer-events-none absolute h-5 w-5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-amber-400 bg-amber-400/20 shadow"
                    style={{ left: `${barSeed.x * 100}%`, top: `${barSeed.y * 100}%` }}
                  />
                )}
              </div>
            </div>

            {/* Right column: Video details, bar seed controls & Analyze CTA */}
            <div className="space-y-4 lg:col-span-5">
              <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-5">
                <div className="space-y-1">
                  <p className="text-[11px] font-medium uppercase tracking-wider text-emerald-400">
                    Ready to Analyze
                  </p>
                  <h2 className="break-all text-lg font-semibold text-white">{job.filename}</h2>
                </div>

                <div className="grid grid-cols-2 gap-2.5 text-xs">
                  <div className="rounded-lg bg-slate-950/60 p-3">
                    <div className="text-[10px] uppercase text-slate-500">Resolution</div>
                    <div className="mt-0.5 font-semibold text-white">
                      {job.metadata.width}×{job.metadata.height}
                    </div>
                  </div>
                  <div className="rounded-lg bg-slate-950/60 p-3">
                    <div className="text-[10px] uppercase text-slate-500">Duration</div>
                    <div className="mt-0.5 font-semibold text-white">
                      {job.metadata.duration_sec.toFixed(1)}s
                    </div>
                  </div>
                  <div className="rounded-lg bg-slate-950/60 p-3">
                    <div className="text-[10px] uppercase text-slate-500">Frame Rate</div>
                    <div className="mt-0.5 font-semibold text-white">
                      {job.metadata.fps.toFixed(1)} fps
                    </div>
                  </div>
                  <div className="rounded-lg bg-slate-950/60 p-3">
                    <div className="text-[10px] uppercase text-slate-500">File Size</div>
                    <div className="mt-0.5 font-semibold text-white">
                      {job.metadata.size_mb} MB
                    </div>
                  </div>
                </div>

                <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-4 space-y-2.5">
                  <div className="flex items-start gap-2 text-xs text-slate-300">
                    <Crosshair className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
                    <div>
                      <p className="font-medium text-white">Optional: Seed Barbell Tracking</p>
                      <p className="mt-0.5 leading-relaxed text-slate-400">
                        Click directly on the barbell end or plate center in the image on the left
                        to guide OpenCV tracking. If you skip this, automatic detection runs.
                      </p>
                    </div>
                  </div>
                  {barSeed && (
                    <div className="flex items-center justify-between rounded-lg bg-amber-500/10 px-3 py-1.5 text-xs text-amber-300">
                      <span>
                        Seed set ({(barSeed.x * 100).toFixed(0)}%, {(barSeed.y * 100).toFixed(0)}%)
                      </span>
                      <button
                        onClick={() => setBarSeed(null)}
                        className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-200 hover:bg-slate-700"
                      >
                        <RotateCcw className="h-3 w-3" /> Clear
                      </button>
                    </div>
                  )}
                </div>

                <div className="flex flex-col gap-2.5 pt-1">
                  <button
                    onClick={handleStartAnalysis}
                    className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-500 px-5 py-3 text-sm font-semibold text-slate-950 hover:bg-emerald-400"
                  >
                    <Play className="h-4 w-4" /> Analyze Squat Video
                  </button>
                  <button
                    onClick={resetAll}
                    className="w-full rounded-xl border border-slate-700 px-5 py-2.5 text-xs font-medium text-slate-300 hover:bg-slate-800"
                  >
                    Upload Different Video
                  </button>
                </div>
              </div>
            </div>
          </div>
        ) : job.status === "processing" ? (
          <div className="mx-auto max-w-xl rounded-2xl border border-slate-800 bg-slate-900/70 p-10 text-center space-y-4">
            <Loader2 className="mx-auto h-10 w-10 animate-spin text-emerald-400" />
            <h2 className="text-xl font-semibold text-white">Analyzing your squat video...</h2>
            <p className="text-sm text-slate-400">{job.stage}</p>
            <div className="h-2.5 overflow-hidden rounded-full bg-slate-800">
              <div
                className="h-full bg-emerald-500 transition-all duration-300"
                style={{ width: `${job.progress}%` }}
              />
            </div>
            <p className="text-xs text-slate-500">{job.progress}% complete</p>
          </div>
        ) : job.status === "failed" ? (
          <div className="mx-auto max-w-2xl rounded-2xl border border-rose-500/40 bg-rose-950/30 p-8 space-y-4">
            <div className="flex items-start gap-3">
              <AlertTriangle className="h-6 w-6 shrink-0 text-rose-400" />
              <div>
                <h2 className="text-lg font-semibold text-white">Analysis failed</h2>
                <p className="mt-1 text-sm text-rose-200">{job.error || "Unknown error occurred."}</p>
              </div>
            </div>
            <div className="flex gap-2">
              <button
                onClick={handleStartAnalysis}
                className="rounded-lg bg-slate-200 px-4 py-2 text-xs font-semibold text-slate-950"
              >
                Retry Analysis
              </button>
              <button
                onClick={resetAll}
                className="rounded-lg border border-slate-700 px-4 py-2 text-xs font-medium text-slate-200"
              >
                Upload Different Video
              </button>
            </div>
          </div>
        ) : job.result ? (
          <div className="grid items-start gap-6 lg:grid-cols-12">
            {/* Left column: Sticky Video + Layers ONLY (no scrollbar) */}
            <div className="lg:sticky lg:top-[68px] lg:col-span-7 lg:self-start">
              <VideoOverlay
                videoUrl={job.video_url}
                overlayFrames={job.result.overlay_frames}
                videoRef={videoRef}
              />
            </div>

            {/* Right column: Summary + Reps + Diagnostics + Findings + Side-View Limitations */}
            <div className="space-y-4 lg:col-span-5">
              <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-[11px] font-medium uppercase tracking-wider text-emerald-400">
                      Overall Assessment
                    </p>
                    <h2 className="text-base font-bold text-white">
                      {job.result.assessment.skill_title}
                    </h2>
                  </div>
                  <span className="rounded-full bg-slate-800 px-2.5 py-1 text-[10px] text-slate-300">
                    {job.result.assessment.fallback_mode ? "Rule Fallback" : "AI Agent"}
                  </span>
                </div>
                <p className="text-xs leading-relaxed text-slate-200">
                  {job.result.assessment.overall_summary}
                </p>
                <div className="grid grid-cols-3 gap-2 pt-1 text-center text-xs">
                  <div className="rounded-lg border border-emerald-500/30 bg-emerald-950/30 py-2">
                    <div className="text-lg font-bold text-emerald-300">
                      {counts.meets_standard || 0}
                    </div>
                    <div className="text-[10px] text-emerald-200/80">Meets</div>
                  </div>
                  <div className="rounded-lg border border-rose-500/30 bg-rose-950/30 py-2">
                    <div className="text-lg font-bold text-rose-300">
                      {counts.does_not_meet_standard || 0}
                    </div>
                    <div className="text-[10px] text-rose-200/80">Needs Work</div>
                  </div>
                  <div className="rounded-lg border border-amber-500/30 bg-amber-950/30 py-2">
                    <div className="text-lg font-bold text-amber-300">
                      {counts.cannot_assess || 0}
                    </div>
                    <div className="text-[10px] text-amber-200/80">
                      Cannot Assess
                      {(counts.cannot_assess || 0) === 0 &&
                        job.result.assessment.side_view_limitations.length > 0 && (
                          <span className="block text-[9px] text-amber-300/70">
                            ({job.result.assessment.side_view_limitations.length} side-view below)
                          </span>
                        )}
                    </div>
                  </div>
                </div>
                <p className="text-[10px] text-slate-500">
                  Evaluator: {job.result.assessment.model_used}
                  {job.result.assessment.llm_error ? ` (LLM error: ${job.result.assessment.llm_error})` : ""}
                </p>
              </div>

              <RepTimeline
                reps={job.result.reps}
                selectedRep={selectedRep}
                onSelectRep={setSelectedRep}
                onSeek={handleSeek}
              />

              {/* Framing & Tracking Diagnostics */}
              <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs space-y-2">
                <h3 className="font-semibold text-white">Tracking &amp; Framing Diagnostics</h3>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 text-slate-300">
                  <div className="rounded-lg bg-slate-950/60 p-2.5">
                    <div className="text-[10px] uppercase text-slate-500">Pose Detected</div>
                    <div className="mt-0.5 font-semibold text-white">
                      {Math.round(job.result.framing_stats.detection_rate * 100)}%
                    </div>
                  </div>
                  <div className="rounded-lg bg-slate-950/60 p-2.5">
                    <div className="text-[10px] uppercase text-slate-500">Bar Tracked</div>
                    <div className="mt-0.5 font-semibold text-white">
                      {Math.round(job.result.bar_summary.tracked_ratio * 100)}%
                    </div>
                  </div>
                  <div className="rounded-lg bg-slate-950/60 p-2.5">
                    <div className="text-[10px] uppercase text-slate-500">Facing Side</div>
                    <div className="mt-0.5 font-semibold capitalize text-white">
                      {job.result.facing_side}
                    </div>
                  </div>
                  <div className="rounded-lg bg-slate-950/60 p-2.5">
                    <div className="text-[10px] uppercase text-slate-500">Analysis FPS</div>
                    <div className="mt-0.5 font-semibold text-white">
                      {job.result.effective_fps}
                    </div>
                  </div>
                </div>
                {job.result.framing_stats.likely_non_side_view && (
                  <p className="text-amber-300">
                    Warning: Shoulder spread suggests the camera may be angled away from a pure side view.
                    Findings are gated to{" "}
                    <span className="rounded bg-amber-500/15 px-1.5 py-0.5 font-medium text-amber-200">
                      Cannot Assess
                    </span>.
                  </p>
                )}
                {job.result.bar_summary.warning && (
                  <p className="text-amber-300">{job.result.bar_summary.warning}</p>
                )}
              </div>

              <FindingsList
                findings={job.result.assessment.findings}
                selectedRep={selectedRep}
                onSeek={handleSeek}
              />

              {/* Side-view limitations summary */}
              <div className="rounded-xl border border-amber-500/30 bg-slate-900/60 p-4 space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-amber-300">
                    Cannot Assess From Side View ({job.result.assessment.side_view_limitations.length})
                  </h3>
                  <span className="rounded-full border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 text-[10px] font-medium text-amber-300">
                    Cannot Assess
                  </span>
                </div>
                <div className="space-y-2">
                  {job.result.assessment.side_view_limitations.map((lim) => (
                    <div
                      key={lim.id}
                      className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-1"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <span className="text-xs font-semibold text-slate-100">{lim.name}</span>
                        <span className="shrink-0 text-[10px] text-slate-500">{lim.source_section}</span>
                      </div>
                      {lim.reason && (
                        <p className="text-[11px] leading-relaxed text-slate-400">{lim.reason}</p>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        ) : null}
      </main>
    </div>
  );
}
