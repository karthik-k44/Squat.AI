import React, { useRef, useState } from "react";
import type { AnalysisResult, FindingStatus } from "../types";
import { FindingsList } from "./FindingsList";
import { RepTimeline } from "./RepTimeline";
import { VideoOverlay } from "./VideoOverlay";

interface ResultsViewProps {
  result: AnalysisResult;
  videoUrl: string;
}

export const ResultsView: React.FC<ResultsViewProps> = ({ result, videoUrl }) => {
  const [selectedRep, setSelectedRep] = useState<number | "all">("all");
  const videoRef = useRef<HTMLVideoElement>(null);
  const { assessment } = result;

  const counts: Partial<Record<FindingStatus, number>> = {};
  for (const f of assessment.findings) counts[f.status] = (counts[f.status] ?? 0) + 1;
  const notSideOn = result.reps.filter((r) => !r.side_view).map((r) => r.rep_number);

  const handleSeek = (timeSec: number) => {
    const v = videoRef.current;
    if (!v) return;
    v.currentTime = Math.max(0, timeSec);
    v.pause();
  };

  if (result.reps.length === 0) {
    // Without a squat the joints may be guesses, so no markings, scores or rules are shown.
    return (
      <div className="grid items-start gap-6 lg:grid-cols-12">
        <div className="lg:col-span-7">
          <video src={videoUrl} controls playsInline className="max-h-[75vh] w-full rounded-2xl bg-black" />
        </div>
        <div className="space-y-2 rounded-2xl border border-amber-500/30 bg-slate-900/70 p-5 lg:col-span-5">
          <h2 className="text-base font-bold text-white">No squat found</h2>
          <p className="text-sm leading-relaxed text-slate-200">{assessment.overall_summary}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="grid items-start gap-6 lg:grid-cols-12">
      {/* Left column: Sticky Video + Layers ONLY (no scrollbar) */}
      <div className="lg:sticky lg:top-[68px] lg:col-span-7 lg:self-start">
        <VideoOverlay
          videoUrl={videoUrl}
          overlayFrames={result.overlay_frames}
          videoRef={videoRef}
        />
      </div>

      {/* Right column: Summary + Reps + Diagnostics + Findings + Side-View Limitations */}
      <div className="space-y-4 lg:col-span-5">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
          <div className="flex items-start justify-between gap-2">
            <div>
              <p className="text-[11px] font-medium uppercase tracking-wider text-emerald-400">
                Overall assessment
              </p>
              <h2 className="text-base font-bold text-white">
                {assessment.skill_title}
              </h2>
            </div>
            <span className="rounded-full bg-slate-800 px-2.5 py-1 text-[10px] text-slate-300">
              {assessment.evaluator === "agent" ? "AI coach" : "Measurements only"}
            </span>
          </div>
          <p className="text-xs leading-relaxed text-slate-200">
            {assessment.overall_summary}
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
                Cannot assess
              </div>
            </div>
          </div>
          {assessment.notice && (
            <p className="text-xs text-amber-300">{assessment.notice}</p>
          )}
          {assessment.priorities.length > 0 && (
            <div className="space-y-2 border-t border-slate-800 pt-3">
              <h3 className="text-xs font-semibold text-white">What to work on next</h3>
              <ol className="space-y-2">
                {assessment.priorities.map((p, i) => (
                  <li key={p.rule_id} className="text-xs leading-relaxed text-slate-300">
                    <strong className="text-white">
                      {i + 1}. {p.rule_name}
                    </strong>{" "}
                    <button
                      onClick={() => handleSeek(p.timestamp_sec)}
                      className="text-sky-300 underline-offset-2 hover:underline"
                    >
                      (rep {p.reps.join(", ")}, see it)
                    </button>
                    <span className="block">{p.feedback}</span>
                  </li>
                ))}
              </ol>
            </div>
          )}
        </div>

        <RepTimeline
          reps={result.reps}
          selectedRep={selectedRep}
          onSelectRep={setSelectedRep}
          onSeek={handleSeek}
        />

        {/* Framing & Tracking Diagnostics */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs space-y-2">
          <h3 className="font-semibold text-white">Video quality</h3>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 text-slate-300">
            <div className="rounded-lg bg-slate-950/60 p-2.5">
              <div className="text-[10px] uppercase text-slate-500">Lifter visible</div>
              <div className="mt-0.5 font-semibold text-white">
                {Math.round(result.framing_stats.detection_rate * 100)}%
              </div>
            </div>
            <div className="rounded-lg bg-slate-950/60 p-2.5">
              <div className="text-[10px] uppercase text-slate-500">Bar tracked</div>
              <div className="mt-0.5 font-semibold text-white">
                {result.bar_summary.bar_found
                  ? `${Math.round(result.bar_summary.tracked_ratio * 100)}%`
                  : "Not found"}
              </div>
            </div>
            <div className="rounded-lg bg-slate-950/60 p-2.5">
              <div className="text-[10px] uppercase text-slate-500">Side filmed</div>
              <div className="mt-0.5 font-semibold capitalize text-white">
                {notSideOn.length > 0 && notSideOn.length === result.reps.length
                  ? "Not side-on"
                  : result.facing_side}
              </div>
            </div>
          </div>
          {notSideOn.length > 0 && (
            <p className="text-amber-300">
              Not filmed from the side, so marked “Cannot assess”: rep {notSideOn.join(", ")}.
            </p>
          )}
          {result.bar_summary.warning && (
            <p className="text-amber-300">{result.bar_summary.warning}</p>
          )}
        </div>

        <FindingsList
          findings={assessment.findings}
          selectedRep={selectedRep}
          onSeek={handleSeek}
        />

        {/* Rules listed once because this app does not check them on each rep */}
        <div className="rounded-xl border border-amber-500/30 bg-slate-900/60 p-4 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-amber-300">
              Not checked from a side view ({assessment.side_view_limitations.length})
            </h3>
          </div>
          <div className="space-y-2">
            {assessment.side_view_limitations.map((lim) => (
              <div
                key={lim.id}
                className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-1"
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="text-xs font-semibold text-slate-100">{lim.name}</span>
                  <span className="shrink-0 text-[10px] text-slate-500">{lim.source_section}</span>
                </div>
                <p className="text-[11px] leading-relaxed text-slate-300">{lim.standard}</p>
                <p className="text-[11px] leading-relaxed text-slate-400">{lim.reason}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
