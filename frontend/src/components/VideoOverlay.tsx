import React, { useEffect, useRef, useState } from "react";
import { Layers, Eye, AlertTriangle } from "lucide-react";
import type { OverlayFrame } from "../types";

interface VideoOverlayProps {
  videoUrl: string;
  overlayFrames: OverlayFrame[];
  videoRef: React.RefObject<HTMLVideoElement>;
  onTimeUpdate?: (timeSec: number) => void;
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
  onTimeUpdate,
}) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [showSkeleton, setShowSkeleton] = useState(true);
  const [showBarPath, setShowBarPath] = useState(true);
  const [showDepthPlane, setShowDepthPlane] = useState(true);
  const [showMidfootPlumb, setShowMidfootPlumb] = useState(true);
  const [activeBarSource, setActiveBarSource] = useState<string>("");
  const [lowConfidence, setLowConfidence] = useState(false);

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
        if (onTimeUpdate) onTimeUpdate(t);

        const idx = findClosestFrame(overlayFrames, t);
        if (idx >= 0) {
          const fr = overlayFrames[idx];
          const lms = fr.landmarks;
          const prx = fr.proxies;
          const bar = fr.bar;

          setActiveBarSource(bar?.source || "");
          setLowConfidence(!fr.detected || (bar?.source?.includes("proxy") ?? false));

          const px = (x: number) => x * targetW;
          const py = (y: number) => y * targetH;

          // 1. Midfoot vertical plumb line (dashed cyan — estimated balance reference)
          if (showMidfootPlumb && prx?.midfoot_proxy && prx.midfoot_proxy.visibility > 0.25) {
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
          if (showDepthPlane && prx?.hip_crease_proxy && prx?.patella_top_proxy) {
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

            // Solid dots for observed landmarks
            for (const pt of Object.values(lms)) {
              if (pt.visibility < 0.3) continue;
              ctx.fillStyle = pt.visibility >= 0.6 ? "#f8fafc" : "#fbbf24";
              ctx.beginPath();
              ctx.arc(px(pt.x), py(pt.y), 4 * dpr, 0, Math.PI * 2);
              ctx.fill();
            }
            ctx.restore();
          }

          // 4. Bar path trail (solid amber if tracked directly, dashed pink if shoulder proxy)
          if (showBarPath) {
            const startTrail = Math.max(0, idx - 90);
            ctx.save();
            ctx.lineWidth = 3 * dpr;
            let started = false;
            ctx.beginPath();
            for (let k = startTrail; k <= idx; k++) {
              const bp = overlayFrames[k].bar;
              if (!bp || bp.x === null || bp.y === null) {
                started = false;
                continue;
              }
              if (!started) {
                ctx.moveTo(px(bp.x), py(bp.y));
                started = true;
              } else {
                ctx.lineTo(px(bp.x), py(bp.y));
              }
            }
            const isProxy = bar?.source?.includes("proxy") ?? false;
            ctx.strokeStyle = isProxy ? "rgba(244, 114, 182, 0.85)" : "rgba(251, 191, 36, 0.95)";
            if (isProxy) ctx.setLineDash([5 * dpr, 5 * dpr]);
            ctx.stroke();

            if (bar && bar.x !== null && bar.y !== null) {
              ctx.setLineDash([]);
              ctx.beginPath();
              ctx.arc(px(bar.x), py(bar.y), 7 * dpr, 0, Math.PI * 2);
              if (isProxy) {
                ctx.strokeStyle = "#f472b6";
                ctx.lineWidth = 2.5 * dpr;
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
  }, [overlayFrames, showSkeleton, showBarPath, showDepthPlane, showMidfootPlumb, videoRef, onTimeUpdate]);

  return (
    <div className="space-y-3">
      <div className="relative overflow-hidden rounded-2xl border border-slate-800 bg-black">
        <video
          ref={videoRef}
          src={videoUrl}
          controls
          playsInline
          className="block max-h-[calc(100vh-185px)] w-full object-contain"
        />
        <canvas
          ref={canvasRef}
          className="pointer-events-none absolute inset-0 h-full w-full"
        />
        {lowConfidence && (
          <div className="pointer-events-none absolute left-3 top-3 flex items-center gap-1.5 rounded-full bg-amber-500/90 px-3 py-1 text-xs font-medium text-slate-950 shadow">
            <AlertTriangle className="h-3.5 w-3.5" />
            {activeBarSource.includes("proxy") ? "Bar occluded (estimated proxy)" : "Low pose confidence"}
          </div>
        )}
      </div>

      {/* Layer toggles + Observed vs Estimated legend */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-2.5 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <span className="flex items-center gap-1 text-slate-400 mr-1">
            <Layers className="h-3.5 w-3.5" /> Layers:
          </span>
          {[
            { label: "Skeleton", active: showSkeleton, set: setShowSkeleton },
            { label: "Bar Path", active: showBarPath, set: setShowBarPath },
            { label: "Depth Plane", active: showDepthPlane, set: setShowDepthPlane },
            { label: "Midfoot Plumb", active: showMidfootPlumb, set: setShowMidfootPlumb },
          ].map((btn) => (
            <button
              key={btn.label}
              onClick={() => btn.set(!btn.active)}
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
            <span className="inline-block h-2.5 w-2.5 rounded-full bg-slate-100" /> Observed
          </span>
          <span className="flex items-center gap-1">
            <span className="inline-block h-2.5 w-2.5 rounded-full border-2 border-emerald-400" /> Est. Proxy
          </span>
          <span className="flex items-center gap-1">
            <span className="inline-block h-2.5 w-2.5 rounded-full bg-amber-400" /> Tracked Bar
          </span>
          <span className="flex items-center gap-1">
            <span className="inline-block h-2.5 w-2.5 rounded-full border-2 border-pink-400" /> Bar Proxy
          </span>
        </div>
      </div>
    </div>
  );
};
