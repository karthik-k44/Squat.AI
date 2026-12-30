import React, { useState } from "react";
import { CheckCircle2, XCircle, HelpCircle, Clock, BookOpen, AlertTriangle } from "lucide-react";
import type { Finding, FindingStatus } from "../types";

interface FindingsListProps {
  findings: Finding[];
  selectedRep: number | "all";
  onSeek: (timeSec: number) => void;
}

const STATUS_META: Record<
  FindingStatus,
  { label: string; badge: string; icon: React.ReactNode }
> = {
  meets_standard: {
    label: "Meets standard",
    badge: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
    icon: <CheckCircle2 className="h-3.5 w-3.5" />,
  },
  does_not_meet_standard: {
    label: "Does not meet standard",
    badge: "border-rose-500/40 bg-rose-500/15 text-rose-300",
    icon: <XCircle className="h-3.5 w-3.5" />,
  },
  cannot_assess: {
    label: "Cannot assess",
    badge: "border-amber-500/40 bg-amber-500/15 text-amber-300",
    icon: <HelpCircle className="h-3.5 w-3.5" />,
  },
};

export const FindingsList: React.FC<FindingsListProps> = ({
  findings,
  selectedRep,
  onSeek,
}) => {
  const [statusFilter, setStatusFilter] = useState<FindingStatus | "all">("all");

  const filtered = findings.filter((f) => {
    if (selectedRep !== "all" && f.rep_number !== selectedRep) return false;
    if (statusFilter !== "all" && f.status !== statusFilter) return false;
    return true;
  });

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-white">
          Rep-by-rep findings ({filtered.length})
        </h3>
        <div className="flex flex-wrap gap-1.5 text-xs">
          {(["all", "does_not_meet_standard", "meets_standard", "cannot_assess"] as const).map(
            (key) => (
              <button
                key={key}
                onClick={() => setStatusFilter(key)}
                className={`rounded-md px-2.5 py-1 font-medium transition ${
                  statusFilter === key
                    ? "bg-slate-200 text-slate-950"
                    : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                }`}
              >
                {key === "all"
                  ? "All"
                  : key === "does_not_meet_standard"
                  ? "Issues"
                  : key === "meets_standard"
                  ? "Meets"
                  : "Cannot Assess"}
              </button>
            )
          )}
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-6 text-center text-xs text-slate-400">
          No findings match the current filter.
        </div>
      ) : (
        <div className="space-y-3">
          {filtered.map((f, i) => {
            const meta = STATUS_META[f.status] || STATUS_META.cannot_assess;
            return (
              <div
                key={`${f.rep_number}-${f.rule_id}-${i}`}
                className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-2.5"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2 text-xs text-slate-400">
                      <span className="font-semibold text-slate-200">Rep {f.rep_number}</span>
                      <span>•</span>
                      <button
                        onClick={() => onSeek(f.timestamp_sec)}
                        className="inline-flex items-center gap-1 rounded bg-slate-800 px-1.5 py-0.5 text-sky-300 hover:bg-slate-700"
                      >
                        <Clock className="h-3 w-3" /> {f.timestamp_sec.toFixed(2)}s
                        {` · frame ${f.frame_idx}`}
                      </button>
                    </div>
                    <h4 className="mt-1 text-sm font-semibold text-white">{f.rule_name}</h4>
                  </div>
                  <span
                    className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${meta.badge}`}
                  >
                    {meta.icon}
                    {meta.label}
                  </span>
                </div>

                <div className="flex items-start gap-1.5 text-[11px] text-slate-400">
                  <BookOpen className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" />
                  <span>
                    <strong className="text-slate-300">{f.source_section}</strong>
                    {f.source_pages ? ` · ${f.source_pages}` : ""}
                    <span className="block italic">“{f.source_quote}”</span>
                  </span>
                </div>

                {f.measurement && (
                  <div className="rounded-lg bg-slate-950/70 px-3 py-1.5 text-[11px] text-slate-300">
                    {f.measurement}
                    {f.decided_by === "agent" ? " (judged by the AI coach)" : ""}
                  </div>
                )}

                <p className="text-xs leading-relaxed text-slate-200">{f.explanation}</p>

                {f.actionable_feedback && f.status !== "cannot_assess" && (
                  <p className="rounded-lg border border-emerald-500/20 bg-emerald-950/20 px-3 py-2 text-xs text-emerald-200/90">
                    <strong className="text-emerald-300">Cue:</strong> {f.actionable_feedback}
                  </p>
                )}

                {f.uncertainty && (
                  <p className="flex items-start gap-1.5 text-[11px] text-amber-300/90">
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    <span>{f.uncertainty}</span>
                  </p>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
