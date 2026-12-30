import React from "react";
import { AlertTriangle, Loader2 } from "lucide-react";

export const ProgressPanel: React.FC<{ stage: string; progress: number }> = ({ stage, progress }) => (
  <div className="mx-auto max-w-xl rounded-2xl border border-slate-800 bg-slate-900/70 p-10 text-center space-y-4">
    <Loader2 className="mx-auto h-10 w-10 animate-spin text-emerald-400" />
    <h2 className="text-xl font-semibold text-white">Analyzing your squat video...</h2>
    <p className="text-sm text-slate-400">{stage}</p>
    <div className="h-2.5 overflow-hidden rounded-full bg-slate-800">
      <div
        className="h-full bg-emerald-500 transition-all duration-300"
        style={{ width: `${progress}%` }}
      />
    </div>
    <p className="text-xs text-slate-500">{progress}% complete</p>
  </div>
);

interface FailurePanelProps {
  error: string | null;
  onRetry: () => void;
  onReset: () => void;
}

export const FailurePanel: React.FC<FailurePanelProps> = ({ error, onRetry, onReset }) => (
  <div className="mx-auto max-w-2xl rounded-2xl border border-rose-500/40 bg-rose-950/30 p-8 space-y-4">
    <div className="flex items-start gap-3">
      <AlertTriangle className="h-6 w-6 shrink-0 text-rose-400" />
      <div>
        <h2 className="text-lg font-semibold text-white">Analysis failed</h2>
        <p className="mt-1 text-sm text-rose-200">{error || "Unknown error occurred."}</p>
      </div>
    </div>
    <div className="flex gap-2">
      <button
        onClick={onRetry}
        className="rounded-lg bg-slate-200 px-4 py-2 text-xs font-semibold text-slate-950"
      >
        Retry Analysis
      </button>
      <button
        onClick={onReset}
        className="rounded-lg border border-slate-700 px-4 py-2 text-xs font-medium text-slate-200"
      >
        Upload Different Video
      </button>
    </div>
  </div>
);
