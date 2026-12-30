import React, { useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, Eye, Layers, Pause, Play } from "lucide-react";
import type { OverlayFrame } from "../types";

interface VideoOverlayProps {
  videoUrl: string;
  overlayFrames: OverlayFrame[];
  videoRef: React.RefObject<HTMLVideoElement>;
}

const SKELETON_EDGES: Array<[string, string]> = [
  ["ear", "shoulder"],
  ["nose", "ear"],
  ["shoulder", "elbow"],
  ["elbow", "wrist"],
  ["shoulder", "hip"],
  ["hip", "knee"],
  ["knee", "ankle"],
  ["ankle", "heel"],
  ["heel", "foot_index"],
  ["ankle", "foot_index"],
];

function findClosestFrame(frames: OverlayFrame[], t: number): number {
  if (frames.length === 0) return -1;
  let lo = 0;
  let hi = frames.length - 1;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (frames[mid].timestamp < t) lo = mid + 1;
    else hi = mid;
  }
  if (lo > 0 && Math.abs(frames[lo - 1].timestamp - t) < Math.abs(frames[lo].timestamp - t)) {
    return lo - 1;
  }
  return lo;
}

export const VideoOverlay: React.FC<VideoOverlayProps> = ({
  videoUrl,
  overlayFrames,
  videoRef,
}) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [showSkeleton, setShowSkeleton] = useState(true);
  const [showBarPath, setShowBarPath] = useState(true);
  const [showDepthPlane, setShowDepthPlane] = useState(true);
  const [showMidfootPlumb, setShowMidfootPlumb] = useState(true);
  const [notice, setNotice] = useState("");
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [slow, setSlow] = useState(false);
  const [loadError, setLoadError] = useState(false);

  const togglePlay = () => {
    const video = videoRef.current;
    if (!video) return;
    if (video.paused) video.play().catch(() => setLoadError(true));
    else video.pause();
  };

  const toggleSlow = () => {
    if (videoRef.current) videoRef.current.playbackRate = slow ? 1 : 0.5;
    setSlow(!slow);
  };

  const hasBar = useMemo(() => overlayFrames.some((f) => f.bar?.x != null), [overlayFrames]);

  useEffect(() => {
    let rafId = 0;

    const draw = () => {
      const video = videoRef.current;
      const canvas = canvasRef.current;
      if (!video || !canvas) {
        rafId = requestAnimationFrame(draw);
        return;
      }

      const rect = video.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      const targetW = Math.max(1, Math.round(rect.width * dpr));
      const targetH = Math.max(1, Math.round(rect.height * dpr));
      if (canvas.width !== targetW || canvas.height !== targetH) {
        canvas.width = targetW;
        canvas.height = targetH;
      }

      const ctx = canvas.getContext("2d");
      if (ctx) {
        ctx.clearRect(0, 0, targetW, targetH);
        const t = video.currentTime || 0;
        setTime(t);

        const idx = findClosestFrame(overlayFrames, t);
        if (idx >= 0) {
          const fr = overlayFrames[idx];
          const lms = fr.landmarks;
          const prx = fr.proxies;
          const bar = fr.bar;

          const barLost = hasBar && bar?.x == null;
          setNotice(!lms ? "Lifter not detected here" : barLost ? "Bar not visible here" : "");

          // The picture is letterboxed inside the player, so map onto the picture, not the player.
          const vw = video.videoWidth || targetW;
          const vh = video.videoHeight || targetH;
          const scale = Math.min(targetW / vw, targetH / vh);
          const left = (targetW - vw * scale) / 2;
          const top = (targetH - vh * scale) / 2;
          const px = (x: number) => left + x * vw * scale;
          const py = (y: number) => top + y * vh * scale;

          const isHidden = (name: string) => lms?.[name]?.source === "estimated_hidden";

          // 1. Midfoot vertical plumb line (dashed cyan — estimated balance reference)
          if (showMidfootPlumb && !isHidden("heel") && prx?.midfoot_proxy && prx.midfoot_proxy.visibility > 0.25) {
            const mx = px(prx.midfoot_proxy.x);
            ctx.save();
            ctx.strokeStyle = "rgba(56, 189, 248, 0.75)";
            ctx.lineWidth = 2 * dpr;
            ctx.setLineDash([6 * dpr, 6 * dpr]);
            ctx.beginPath();
            ctx.moveTo(mx, py(0.05));
            ctx.lineTo(mx, py(prx.midfoot_proxy.y));
            ctx.stroke();
            ctx.restore();
          }

          // 2. Depth plane (estimated hip crease B vs top of patella A)
          if (showDepthPlane && !isHidden("hip") && !isHidden("knee") && prx?.hip_crease_proxy && prx?.patella_top_proxy) {
            const patY = py(prx.patella_top_proxy.y);
            const hipY = py(prx.hip_crease_proxy.y);
            const isBelow = prx.hip_crease_proxy.y > prx.patella_top_proxy.y;

            ctx.save();
            ctx.strokeStyle = isBelow ? "rgba(52, 211, 153, 0.85)" : "rgba(251, 191, 36, 0.85)";
            ctx.lineWidth = 2 * dpr;
            ctx.setLineDash([5 * dpr, 5 * dpr]);
            ctx.beginPath();
            ctx.moveTo(Math.max(0, px(prx.patella_top_proxy.x) - 100 * dpr), patY);
            ctx.lineTo(Math.min(targetW, px(prx.patella_top_proxy.x) + 100 * dpr), patY);
            ctx.stroke();

            // Hollow circles for estimated proxies
            ctx.setLineDash([]);
            ctx.lineWidth = 2 * dpr;
            ctx.strokeStyle = "#34d399";
            ctx.beginPath();
            ctx.arc(px(prx.hip_crease_proxy.x), hipY, 6 * dpr, 0, Math.PI * 2);
            ctx.stroke();

            ctx.strokeStyle = "#38bdf8";
            ctx.beginPath();
            ctx.arc(px(prx.patella_top_proxy.x), patY, 6 * dpr, 0, Math.PI * 2);
            ctx.stroke();
            ctx.restore();
          }

          // 3. Skeleton (solid = observed pose keypoints)
          if (showSkeleton && lms) {
            ctx.save();
            ctx.strokeStyle = "rgba(226, 232, 240, 0.85)";
            ctx.lineWidth = 2.5 * dpr;
            for (const [a, b] of SKELETON_EDGES) {
              const pa = lms[a];
              const pb = lms[b];
              if (!pa || !pb || pa.visibility < 0.3 || pb.visibility < 0.3) continue;
              ctx.beginPath();
              ctx.moveTo(px(pa.x), py(pa.y));
              ctx.lineTo(px(pb.x), py(pb.y));
              ctx.stroke();
            }

            // Solid dots are measured; hollow dots are guesses for joints hidden behind the plate.
            for (const pt of Object.values(lms)) {
              if (pt.visibility < 0.3) continue;
              ctx.beginPath();
              ctx.arc(px(pt.x), py(pt.y), 4 * dpr, 0, Math.PI * 2);
              if (pt.source === "estimated_hidden") {
                ctx.lineWidth = 2 * dpr;
                ctx.strokeStyle = "#f472b6";
                ctx.stroke();
              } else {
                ctx.fillStyle = "#f8fafc";
                ctx.fill();
              }
            }
            ctx.restore();
          }

          // 4. Bar path: solid where the bar was measured, dashed across short gaps
          if (showBarPath) {
            ctx.save();
            ctx.lineWidth = 3 * dpr;
            ctx.strokeStyle = "rgba(251, 191, 36, 0.95)";
            for (let k = Math.max(1, idx - 90); k <= idx; k++) {
              const a = overlayFrames[k - 1].bar;
              const b = overlayFrames[k].bar;
              if (a?.x == null || a.y == null || b?.x == null || b.y == null) continue;
              const estimated = a.source === "interpolated" || b.source === "interpolated";
              ctx.setLineDash(estimated ? [4 * dpr, 4 * dpr] : []);
              ctx.beginPath();
              ctx.moveTo(px(a.x), py(a.y));
              ctx.lineTo(px(b.x), py(b.y));
              ctx.stroke();
            }
            ctx.setLineDash([]);
            if (bar?.x != null && bar.y != null) {
              if (bar.radius) {
                ctx.lineWidth = 1.5 * dpr;
                ctx.strokeStyle = "rgba(251, 191, 36, 0.6)";
                ctx.beginPath();
                ctx.arc(px(bar.x), py(bar.y), bar.radius * vh * scale, 0, Math.PI * 2);
                ctx.stroke();
              }
              ctx.beginPath();
              ctx.arc(px(bar.x), py(bar.y), 6 * dpr, 0, Math.PI * 2);
              if (bar.source === "interpolated") {
                ctx.lineWidth = 2.5 * dpr;
                ctx.strokeStyle = "#fbbf24";
                ctx.stroke();
              } else {
                ctx.fillStyle = "#fbbf24";
                ctx.fill();
              }
            }
            ctx.restore();
          }
        }
      }

      rafId = requestAnimationFrame(draw);
    };

    rafId = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(rafId);
  }, [overlayFrames, hasBar, showSkeleton, showBarPath, showDepthPlane, showMidfootPlumb, videoRef]);

  return (
    <div className="space-y-3">
      <div className="relative overflow-hidden rounded-2xl border border-slate-800 bg-black">
        <video
          ref={videoRef}
          src={videoUrl}
          playsInline
          muted
          disablePictureInPicture
          onClick={togglePlay}
          onPlay={() => setPlaying(true)}
          onPause={() => setPlaying(false)}
          onLoadedMetadata={(e) => setDuration(e.currentTarget.duration || 0)}
          onError={() => setLoadError(true)}
          className="block max-h-[calc(100vh-235px)] cursor-pointer w-full object-contain"
        />
        <canvas
          ref={canvasRef}
          className="pointer-events-none absolute inset-0 h-full w-full"
        />
        {loadError && (
          <div className="absolute inset-0 flex items-center justify-center bg-slate-950/90 p-6 text-center text-sm text-rose-200">
            This video could not be played. Please upload it again.
          </div>
        )}
        {notice && (
          <div className="pointer-events-none absolute left-3 top-3 flex items-center gap-1.5 rounded-full bg-amber-500/90 px-3 py-1 text-xs font-medium text-slate-950 shadow">
            <AlertTriangle className="h-3.5 w-3.5" />
            {notice}
          </div>
        )}
      </div>

      {/* Controls sit below the picture so they never cover the lifter's feet */}
      <div className="flex items-center gap-3 rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-2 text-xs text-slate-300">
        <button
          onClick={togglePlay}
          aria-label={playing ? "Pause" : "Play"}
          className="rounded-md bg-emerald-500 p-1.5 text-slate-950 hover:bg-emerald-400"
        >
          {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
        </button>
        <input
          type="range"
          aria-label="Position in video"
          min={0}
          max={duration || 1}
          step={0.01}
          value={Math.min(time, duration || 1)}
          onChange={(e) => {
            if (videoRef.current) videoRef.current.currentTime = Number(e.target.value);
          }}
          className="min-w-0 flex-1 accent-emerald-500"
        />
        <span className="shrink-0 tabular-nums">
          {time.toFixed(1)} / {duration.toFixed(1)}s
        </span>
        <button
          onClick={toggleSlow}
          aria-pressed={slow}
          className={`shrink-0 rounded-md px-2 py-1 font-medium ${
            slow ? "bg-emerald-500/20 text-emerald-300" : "bg-slate-800 hover:text-white"
          }`}
        >
          Slow
        </button>
      </div>

      {/* Layer toggles + Observed vs Estimated legend */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-2.5 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <span className="flex items-center gap-1 text-slate-400 mr-1">
            <Layers className="h-3.5 w-3.5" /> Layers:
          </span>
          {[
            { label: "Skeleton", active: showSkeleton, set: setShowSkeleton },
            { label: "Bar path", active: showBarPath, set: setShowBarPath },
            { label: "Depth line", active: showDepthPlane, set: setShowDepthPlane },
            { label: "Midfoot line", active: showMidfootPlumb, set: setShowMidfootPlumb },
          ].map((btn) => (
            <button
              key={btn.label}
              onClick={() => btn.set(!btn.active)}
              aria-pressed={btn.active}
              className={`rounded-md px-2.5 py-1 font-medium transition ${
                btn.active
                  ? "bg-emerald-500/20 text-emerald-300 ring-1 ring-emerald-500/40"
                  : "bg-slate-800 text-slate-400 hover:text-slate-200"
              }`}
            >
              {btn.label}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-3 text-slate-400">
          <span className="flex items-center gap-1">
            <Eye className="h-3 w-3" />
            <span className="inline-block h-2.5 w-2.5 rounded-full bg-slate-100" /> Measured joint
          </span>
          <span className="flex items-center gap-1">
            <span className="inline-block h-2.5 w-2.5 rounded-full border-2 border-emerald-400" /> Estimated knee/hip level
          </span>
          <span className="flex items-center gap-1">
            <span className="inline-block h-2.5 w-2.5 rounded-full bg-amber-400" /> Bar (plate center)
          </span>
          <span className="flex items-center gap-1">
            <span className="inline-block h-2.5 w-2.5 rounded-full border-2 border-pink-400" /> Hidden, estimated
          </span>
        </div>
      </div>
    </div>
  );
};
