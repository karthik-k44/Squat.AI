import React, { useRef, useState } from "react";
import { Upload, Video, AlertCircle, CheckCircle2, Info } from "lucide-react";

interface UploadPanelProps {
  uploading: boolean;
  uploadProgress: number;
  error: string | null;
  limits: {
    max_video_mb: number;
    max_video_seconds: number;
    supported_formats: string[];
  };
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
    if (!files || files.length === 0) return;
    onFileSelected(files[0]);
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="text-center space-y-2">
        <h1 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
          Side-View Barbell Squat Analysis
        </h1>
        <p className="mx-auto max-w-2xl text-sm text-slate-400 sm:text-base">
          Upload a side-view squat video to track visible landmarks and bar path, segment repetitions,
          and get structured feedback grounded strictly in the supplied{" "}
          <span className="text-slate-200 font-medium">Starting Strength</span> reference document.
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
          onChange={(e) => handleFiles(e.target.files)}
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
            Side-View Limitations
          </h3>
          <ul className="mt-3 space-y-2 text-xs leading-relaxed text-slate-300">
            <li>• <strong className="text-white">Cannot assess:</strong> stance width, toe-out (~30°), knees shoved out / valgus, grip width, wrist alignment, load (%1RM), or breath hold.</li>
            <li>• Pose models output joint centers rather than exact shorts-crease apex &amp; patella top — depth near parallel carries uncertainty.</li>
            <li>• Unassessable criteria are explicitly labeled <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[11px] font-medium text-amber-300">Cannot Assess</span> rather than guessed.</li>
          </ul>
        </div>
      </div>
    </div>
  );
};
