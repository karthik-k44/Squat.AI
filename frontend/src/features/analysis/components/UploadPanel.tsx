import React, { useRef, useState } from "react";
import { Upload, Video, AlertCircle, CheckCircle2, Info } from "lucide-react";
import type { UploadLimits } from "../types";

interface UploadPanelProps {
  uploading: boolean;
  uploadProgress: number;
  error: string | null;
  limits: UploadLimits;
  onFileSelected: (file: File) => void;
}

export const UploadPanel: React.FC<UploadPanelProps> = ({
  uploading,
  uploadProgress,
  error,
  limits,
  onFileSelected,
}) => {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const handleFiles = (files: FileList | null) => {
    if (uploading || !files || files.length === 0) return;
    onFileSelected(files[0]);
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="text-center space-y-2">
        <h1 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
          Side-View Barbell Squat Analysis
        </h1>
        <p className="mx-auto max-w-2xl text-sm text-slate-400 sm:text-base">
          Upload a squat filmed from the side. You get your joints and bar path drawn on the video, and
          feedback on every rep checked against the{" "}
          <span className="font-medium text-slate-200">Starting Strength</span> squat chapter.
        </p>
      </div>

      {/* Dropzone */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          handleFiles(e.dataTransfer.files);
        }}
        onClick={() => !uploading && inputRef.current?.click()}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            if (!uploading) inputRef.current?.click();
          }
        }}
        role="button"
        tabIndex={0}
        className={`cursor-pointer rounded-2xl border-2 border-dashed p-10 text-center transition ${
          dragging
            ? "border-emerald-400 bg-emerald-500/10"
            : "border-slate-700 bg-slate-900/60 hover:border-slate-500 hover:bg-slate-900"
        } ${uploading ? "pointer-events-none opacity-80" : ""}`}
      >
        <input
          ref={inputRef}
          type="file"
          accept="video/mp4,video/quicktime,video/webm,video/x-msvideo,.mp4,.mov,.webm,.avi,.m4v"
          className="hidden"
          onClick={(e) => e.stopPropagation()}
          onChange={(e) => {
            handleFiles(e.target.files);
            e.target.value = ""; // lets the same file be chosen again after an error
          }}
        />
        <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-400">
          {uploading ? <Video className="h-7 w-7 animate-pulse" /> : <Upload className="h-7 w-7" />}
        </div>
        <h2 className="text-lg font-semibold text-white">
          {uploading ? `Uploading video (${uploadProgress}%)...` : "Drop your squat video here or click to browse"}
        </h2>
        <p className="mt-1 text-xs text-slate-400">
          Supported: {limits.supported_formats.join(", ").toUpperCase()} · Max {limits.max_video_mb} MB · Max{" "}
          {limits.max_video_seconds}s
        </p>

        {uploading && (
          <div className="mx-auto mt-5 h-2 max-w-sm overflow-hidden rounded-full bg-slate-800">
            <div
              className="h-full bg-emerald-500 transition-all duration-150"
              style={{ width: `${uploadProgress}%` }}
            />
          </div>
        )}
      </div>

      {error && (
        <div className="flex items-start gap-3 rounded-xl border border-rose-500/40 bg-rose-950/40 p-4 text-sm text-rose-200">
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-400" />
          <div>
            <p className="font-medium">Upload failed</p>
            <p className="mt-0.5 text-rose-300/90">{error}</p>
          </div>
        </div>
      )}

      {/* Recording guidelines */}
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-5">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
            Best Recording Setup
          </h3>
          <ul className="mt-3 space-y-2 text-xs leading-relaxed text-slate-300">
            <li>• Film from a steady <strong className="text-white">~90° side profile</strong> at roughly hip height.</li>
            <li>• Keep the <strong className="text-white">full body</strong> (head to shoes) and barbell plates inside the frame.</li>
            <li>• Use good lighting and avoid rack uprights blocking the hip, knee, or plate.</li>
            <li>• Include 1–6 repetitions of a single set for clearest rep detection.</li>
          </ul>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-5">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
            <Info className="h-4 w-4 text-sky-400" />
            What a side view cannot show
          </h3>
          <ul className="mt-3 space-y-2 text-xs leading-relaxed text-slate-300">
            <li>• Stance width, toe angle, knees pushed out, grip, wrists, breathing, bar position on the back and the rack walkout are not checked.</li>
            <li>• Joints are located by software, so squats very close to parallel are not called either way.</li>
            <li>• Anything we cannot judge fairly is marked <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[11px] font-medium text-amber-300">Cannot assess</span>, with the reason.</li>
          </ul>
        </div>
      </div>
    </div>
  );
};
