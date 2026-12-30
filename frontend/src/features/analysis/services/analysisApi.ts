import { ApiError, BASE_URL, UNREACHABLE, errorMessage, getJson, request } from "../../../services/http";
import type { HealthInfo, JobState, SeedPoint } from "../types";

export const getHealth = (signal?: AbortSignal) => getJson<HealthInfo>("/health", signal);

export const getJob = (jobId: string, signal?: AbortSignal) =>
  getJson<JobState>(`/jobs/${jobId}`, signal);

export async function startAnalysis(jobId: string, barSeed: SeedPoint | null): Promise<void> {
  await request(`/jobs/${jobId}/analyze`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ bar_seed: barSeed }),
  });
}

export function uploadVideo(file: File, onProgress: (percent: number) => void): Promise<JobState> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${BASE_URL}/upload`);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100));
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText));
        } catch {
          reject(new ApiError("The server sent an unexpected reply.", xhr.status));
        }
      } else {
        const fallback = `Upload failed (HTTP ${xhr.status}).`;
        reject(new ApiError(errorMessage(xhr.responseText, fallback), xhr.status));
      }
    };
    xhr.onerror = () => reject(new ApiError(UNREACHABLE, 0));

    const form = new FormData();
    form.append("file", file);
    xhr.send(form);
  });
}
