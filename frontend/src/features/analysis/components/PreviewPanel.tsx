import React from "react";
import { Crosshair, Play, RotateCcw } from "lucide-react";
import type { JobState, SeedPoint } from "../types";

interface PreviewPanelProps {
  job: JobState;
  barSeed: SeedPoint | null;
  onBarSeedChange: (seed: SeedPoint | null) => void;
  onAnalyze: () => void;
  onReset: () => void;
}

export const PreviewPanel: React.FC<PreviewPanelProps> = ({
  job,
  barSeed,
  onBarSeedChange,
  onAnalyze,
  onReset,
}) => {
  const handlePreviewClick = (e: React.MouseEvent<HTMLImageElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = (e.clientX - rect.left) / rect.width;
    const y = (e.clientY - rect.top) / rect.height;
    onBarSeedChange({
      x: Math.max(0, Math.min(1, x)),
      y: Math.max(0, Math.min(1, y)),
    });
  };

  return (
    <div className="grid items-start gap-6 lg:grid-cols-12">
      {/* First frame: click to mark the bar */}
      <div className="lg:col-span-7">
        <div className="relative mx-auto w-fit overflow-hidden rounded-2xl border border-slate-800 bg-black">
          <img
            src={job.preview_url}
            alt="Video first frame preview"
            onClick={handlePreviewClick}
            className="block max-h-[calc(100vh-140px)] max-w-full cursor-crosshair"
          />
          {barSeed && (
            <div
              className="pointer-events-none absolute h-5 w-5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-amber-400 bg-amber-400/20 shadow"
              style={{ left: `${barSeed.x * 100}%`, top: `${barSeed.y * 100}%` }}
            />
          )}
        </div>
      </div>

      {/* Video details and actions */}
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
                <p className="font-medium text-white">Optional: point out the barbell</p>
                <p className="mt-0.5 leading-relaxed text-slate-400">
                  Click the center of the weight plate in the picture. If you skip this, we look
                  for the plate automatically.
                </p>
              </div>
            </div>
            {barSeed && (
              <div className="flex items-center justify-between rounded-lg bg-amber-500/10 px-3 py-1.5 text-xs text-amber-300">
                <span>Barbell marked</span>
                <button
                  onClick={() => onBarSeedChange(null)}
                  className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-200 hover:bg-slate-700"
                >
                  <RotateCcw className="h-3 w-3" /> Clear
                </button>
              </div>
            )}
          </div>

          <div className="flex flex-col gap-2.5 pt-1">
            <button
              onClick={onAnalyze}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-500 px-5 py-3 text-sm font-semibold text-slate-950 hover:bg-emerald-400"
            >
              <Play className="h-4 w-4" /> Analyze Squat Video
            </button>
            <button
              onClick={onReset}
              className="w-full rounded-xl border border-slate-700 px-5 py-2.5 text-xs font-medium text-slate-300 hover:bg-slate-800"
            >
              Upload Different Video
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
