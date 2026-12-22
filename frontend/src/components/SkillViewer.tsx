import React, { useEffect, useState } from "react";
import { RefreshCw, FileCode2 } from "lucide-react";
import type { SkillDoc } from "../types";

export const SkillViewer: React.FC = () => {
  const [skill, setSkill] = useState<SkillDoc | null>(null);
  const [raw, setRaw] = useState<string>("");
  const [showRaw, setShowRaw] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const [sRes, rRes] = await Promise.all([fetch("/api/skill"), fetch("/api/skill/raw")]);
      if (!sRes.ok) throw new Error("Failed to load skill metadata");
      setSkill(await sRes.json());
      if (rRes.ok) setRaw(await rRes.text());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load skill file");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  if (loading) {
    return <div className="py-12 text-center text-sm text-slate-400">Loading skill from disk...</div>;
  }

  if (error || !skill) {
    return (
      <div className="rounded-xl border border-rose-500/40 bg-rose-950/30 p-6 text-sm text-rose-200">
        {error || "Skill not available."}
      </div>
    );
  }

  return (
    <div className="mx-auto w-full max-w-[1680px] space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4 rounded-2xl border border-slate-800 bg-slate-900/70 p-6">
        <div className="space-y-1">
          <p className="text-xs font-medium uppercase tracking-wider text-emerald-400">
            Live Document-Derived Skill (skills/squat_standards.yaml)
          </p>
          <h2 className="text-xl font-bold text-white">{skill.title}</h2>
          <p className="text-xs text-slate-400">
            Source: <span className="text-slate-200">{skill.source_document.filename}</span> —{" "}
            {skill.source_document.description}
          </p>
          <p className="max-w-3xl text-xs text-amber-300/90 pt-1">
            {skill.source_document.page_citation_note}
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => setShowRaw(!showRaw)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-700"
          >
            <FileCode2 className="h-4 w-4" />
            {showRaw ? "Structured View" : "Raw YAML"}
          </button>
          <button
            onClick={load}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
          >
            <RefreshCw className="h-4 w-4" /> Reload
          </button>
        </div>
      </div>

      {showRaw ? (
        <pre className="max-h-[70vh] overflow-auto rounded-xl border border-slate-800 bg-slate-950 p-4 text-xs leading-relaxed text-slate-300">
          {raw}
        </pre>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {skill.criteria.map((c) => {
            const badge =
              c.side_view_status === "assessable"
                ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/40"
                : c.side_view_status === "partial"
                ? "bg-sky-500/15 text-sky-300 border-sky-500/40"
                : "bg-amber-500/15 text-amber-300 border-amber-500/40";
            return (
              <div
                key={c.id}
                className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-2"
              >
                <div className="flex items-start justify-between gap-2">
                  <h3 className="text-sm font-semibold text-white">{c.name}</h3>
                  <span className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-medium ${badge}`}>
                    {c.side_view_status === "cannot_assess"
                      ? "Cannot Assess"
                      : c.side_view_status === "partial"
                      ? "Partial"
                      : "Assessable"}
                  </span>
                </div>
                <p className="text-[11px] text-slate-400">
                  <strong className="text-slate-300">{c.source_section}</strong> · {c.source_pages}
                </p>
                <p className="text-xs leading-relaxed text-slate-300">{c.document_standard}</p>
                <p className="text-[11px] text-slate-400">
                  <strong className="text-slate-300">Side-view note:</strong> {c.side_view_notes}
                </p>
                {!c.has_numeric_threshold && (
                  <p className="text-[11px] text-amber-300/80">
                    No fixed numeric threshold in reference doc ({c.threshold_type}).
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
