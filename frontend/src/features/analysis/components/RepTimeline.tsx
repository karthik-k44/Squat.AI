import React from "react";
import { Play } from "lucide-react";
import type { RepData } from "../types";

interface RepTimelineProps {
  reps: RepData[];
  selectedRep: number | "all";
  onSelectRep: (rep: number | "all") => void;
  onSeek: (timeSec: number) => void;
}

export const RepTimeline: React.FC<RepTimelineProps> = ({
  reps,
  selectedRep,
  onSelectRep,
  onSeek,
}) => {
  if (reps.length === 0) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 text-xs text-slate-400">
        No complete reps were found. The video needs at least one full squat, down and back up, filmed from the side.
      </div>
    );
  }

  return (
    <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
          Detected Repetitions ({reps.length})
        </h3>
        <button
          onClick={() => onSelectRep("all")}
          className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
            selectedRep === "all"
              ? "bg-slate-200 text-slate-950"
              : "bg-slate-800 text-slate-300 hover:bg-slate-700"
          }`}
        >
          Show All Reps
        </button>
      </div>
      <div className="flex flex-wrap gap-2">
        {reps.map((rep) => {
          const active = selectedRep === rep.rep_number;
          return (
            <div
              key={rep.rep_number}
              className={`flex items-center gap-2 rounded-lg border px-3 py-2 text-xs transition ${
                active
                  ? "border-emerald-400 bg-emerald-500/15 text-emerald-200"
                  : "border-slate-700 bg-slate-800/70 text-slate-200 hover:border-slate-500"
              }`}
            >
              <button
                onClick={() => onSelectRep(rep.rep_number)}
                className="font-semibold"
              >
                Rep {rep.rep_number}
              </button>
              <span className="text-slate-400">
                {rep.start_time.toFixed(1)}s–{rep.end_time.toFixed(1)}s
              </span>
              <button
                title="Jump to bottom position"
                onClick={() => onSeek(rep.bottom_time)}
                className="inline-flex items-center gap-1 rounded bg-slate-950/60 px-2 py-0.5 text-[11px] text-amber-300 hover:bg-slate-950"
              >
                <Play className="h-3 w-3" /> Bottom {rep.bottom_time.toFixed(1)}s
              </button>
            </div>
          );
        })}
      </div>
    </div>
  );
};
