export const BASE_URL = "/api";
export const UNREACHABLE = "Could not reach the server. Check that Squat.AI is running, then try again.";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function errorMessage(body: string, fallback: string): string {
  try {
    const detail = JSON.parse(body).detail;
    return typeof detail === "string" ? detail : fallback;
  } catch {
    return fallback;
  }
}

export async function request(path: string, init?: RequestInit): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(`${BASE_URL}${path}`, init);
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) {
    throw new ApiError(
      errorMessage(await res.text(), `Request failed (HTTP ${res.status}).`),
      res.status
    );
  }
  return res;
}

export async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  return (await request(path, { signal })).json();
}
