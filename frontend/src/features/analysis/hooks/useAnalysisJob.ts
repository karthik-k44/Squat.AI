import { useEffect, useState } from "react";
import { ApiError } from "../../../services/http";
import { getHealth, getJob, startAnalysis, uploadVideo } from "../services/analysisApi";
import type { JobState, SeedPoint, UploadLimits } from "../types";

const POLL_INTERVAL_MS = 800;
const MAX_POLL_FAILURES = 8;
const DEFAULT_LIMITS: UploadLimits = {
  max_video_mb: 150,
  max_video_seconds: 90,
  supported_formats: [".mp4", ".mov", ".webm", ".avi", ".m4v"],
};

/** State and actions for one video: upload, analyze, follow progress, start over. */
export function useAnalysisJob() {
  const [job, setJob] = useState<JobState | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [barSeed, setBarSeed] = useState<SeedPoint | null>(null);
  const [limits, setLimits] = useState(DEFAULT_LIMITS);
  const [poseAvailable, setPoseAvailable] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    getHealth(controller.signal)
      .then((health) => {
        setLimits(health.limits);
        setPoseAvailable(health.mediapipe_available);
      })
      .catch(() => {
        // Non-blocking: the default limits stay on screen and the upload reports any real outage.
      });
    return () => controller.abort();
  }, []);

  // Poll while processing. The next poll starts only after the previous one has finished.
  const jobId = job?.job_id;
  const jobStatus = job?.status;
  useEffect(() => {
    if (!jobId || jobStatus !== "processing") return;
    const controller = new AbortController();
    let timer = 0;
    let failures = 0;

    const fail = (error: string) =>
      setJob((prev) => (prev?.job_id === jobId ? { ...prev, status: "failed", error } : prev));

    const poll = async () => {
      try {
        const next = await getJob(jobId, controller.signal);
        if (controller.signal.aborted) return;
        failures = 0;
        setJob(next);
        if (next.status !== "processing") return;
      } catch (err) {
        if (controller.signal.aborted) return;
        if (err instanceof ApiError && err.status === 404) {
          fail("The server restarted and lost this analysis. Please upload the video again.");
          return;
        }
        failures += 1;
        if (failures >= MAX_POLL_FAILURES) {
          fail("Lost contact with the server during the analysis. Check that it is running, then retry.");
          return;
        }
      }
      timer = window.setTimeout(poll, POLL_INTERVAL_MS);
    };

    timer = window.setTimeout(poll, POLL_INTERVAL_MS);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [jobId, jobStatus]);

  const selectFile = async (file: File) => {
    setUploadError(null);
    setUploading(true);
    setUploadProgress(0);
    setBarSeed(null);
    try {
      setJob(await uploadVideo(file, setUploadProgress));
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  };

  const analyze = async () => {
    if (!job) return;
    try {
      await startAnalysis(job.job_id, barSeed);
      setJob({ ...job, status: "processing", progress: 8, stage: "Starting analysis...", error: null });
    } catch (err) {
      const error = err instanceof Error ? err.message : "Failed to start analysis.";
      setJob({ ...job, status: "failed", error });
    }
  };

  const reset = () => {
    setJob(null);
    setBarSeed(null);
    setUploadError(null);
  };

  return {
    job,
    limits,
    poseAvailable,
    uploading,
    uploadProgress,
    uploadError,
    barSeed,
    setBarSeed,
    selectFile,
    analyze,
    reset,
  };
}

export type AnalysisJob = ReturnType<typeof useAnalysisJob>;
