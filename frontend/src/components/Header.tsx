import React from "react";
import { Activity, BookOpen, Upload } from "lucide-react";

export type Tab = "analyze" | "skill";

interface HeaderProps {
  tab: Tab;
  onTabChange: (tab: Tab) => void;
  /** Present only when there is a video to replace. */
  onNewVideo?: () => void;
}

export const Header: React.FC<HeaderProps> = ({ tab, onTabChange, onNewVideo }) => (
  <header className="sticky top-0 z-20 border-b border-slate-800 bg-slate-950/90 backdrop-blur">
    <div className="mx-auto flex w-full max-w-[1680px] items-center justify-between px-4 py-3 sm:px-6 lg:px-8">
      <div className="flex items-center gap-2.5">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-500 text-slate-950 font-black">
          S
        </div>
        <div>
          <span className="text-sm font-bold tracking-tight text-white">Squat.AI</span>
          <span className="ml-2 hidden text-xs text-slate-400 sm:inline">
            Side-view squat feedback
          </span>
        </div>
      </div>

      <div className="flex items-center gap-2">
        <button
          onClick={() => onTabChange("analyze")}
          aria-label="Analyzer"
          className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
            tab === "analyze"
              ? "bg-slate-200 text-slate-950"
              : "text-slate-300 hover:bg-slate-800"
          }`}
        >
          <Activity className="h-3.5 w-3.5" /> <span className="hidden sm:inline">Analyzer</span>
        </button>
        <button
          onClick={() => onTabChange("skill")}
          className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
            tab === "skill"
              ? "bg-slate-200 text-slate-950"
              : "text-slate-300 hover:bg-slate-800"
          }`}
        >
          <BookOpen className="h-3.5 w-3.5" /> Rulebook
        </button>
        {onNewVideo && (
          <button
            onClick={onNewVideo}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-800"
          >
            <Upload className="h-3.5 w-3.5" /> New<span className="hidden sm:inline"> video</span>
          </button>
        )}
      </div>
    </div>
  </header>
);
