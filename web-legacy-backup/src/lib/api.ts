/** One API client for web and Android.
 *
 * The base URL is resolved at runtime, in this order: a value saved in
 * localStorage (the phone points at whichever server the user paired with), a
 * value injected on window, then the page's own origin. The built bundle uses
 * relative paths, so nothing here assumes a host.
 */

const STORAGE_KEY = "fu_api_base";
const ROOT = "/api/v1";

declare global {
  interface Window {
    __FU_API_BASE__?: string;
  }
}

export function apiBase(): string {
  const stored = localStorage.getItem(STORAGE_KEY);
  const value = stored ?? window.__FU_API_BASE__ ?? "";
  return value.replace(/\/+$/, "");
}

export function setApiBase(value: string): void {
  if (value.trim()) {
    localStorage.setItem(STORAGE_KEY, value.trim().replace(/\/+$/, ""));
  } else {
    localStorage.removeItem(STORAGE_KEY);
  }
}

let accessToken: string | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function hasToken(): boolean {
  return accessToken !== null;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function isWeb(): boolean {
  // The Capacitor shell identifies itself; everything else is a browser and
  // uses the cookie refresh route.
  return !/Capacitor/i.test(navigator.userAgent);
}

async function raw(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers ?? {});
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  headers.set("X-Client-Type", isWeb() ? "web" : "mobile");
  return fetch(`${apiBase()}${ROOT}${path}`, {
    ...init,
    headers,
    credentials: "include",
  });
}

export async function refreshSession(): Promise<boolean> {
  const response = await raw("/auth/refresh", { method: "POST" });
  if (!response.ok) {
    setAccessToken(null);
    return false;
  }
  const body = await response.json();
  setAccessToken(body.access_token ?? null);
  return Boolean(body.access_token);
}

export async function api<T = unknown>(path: string, init: RequestInit = {}): Promise<T> {
  let response = await raw(path, init);
  if (response.status === 401 && (await refreshSession())) {
    response = await raw(path, init);
  }
  if (!response.ok) {
    let message = `request failed (${response.status})`;
    try {
      const body = await response.json();
      message = body.detail?.title ?? body.detail ?? message;
    } catch {
      /* the body was not JSON */
    }
    throw new ApiError(response.status, String(message));
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export async function login(username: string, password: string): Promise<void> {
  const form = new URLSearchParams({ username, password });
  const response = await raw("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: form.toString(),
  });
  if (!response.ok) throw new ApiError(response.status, "Wrong username or password");
  const body = await response.json();
  setAccessToken(body.access_token);
}

export async function register(username: string, password: string): Promise<void> {
  const response = await raw("/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new ApiError(response.status, body.detail?.title ?? "Could not create the account");
  }
}

export async function logout(): Promise<void> {
  await raw("/auth/logout", { method: "POST" });
  setAccessToken(null);
}

export async function uploadActivity(file: File): Promise<{ job_id: string; content_location: string }> {
  const body = new FormData();
  body.append("file", file);
  // RFC 9651 quoted string, which is what the server requires.
  const key = `"${crypto.randomUUID()}"`;
  return api("/activities/import", {
    method: "POST",
    body,
    headers: { "Idempotency-Key": key },
  });
}

export async function waitForImport(jobId: string, tries = 20): Promise<ImportJob> {
  for (let attempt = 0; attempt < tries; attempt += 1) {
    const job = await api<ImportJob>(`/activities/import/${jobId}`);
    if (job.status === "done" || job.status === "failed") return job;
    await new Promise((resolve) => setTimeout(resolve, 700));
  }
  return { job_id: jobId, status: "running", activity_id: null, error: null } as ImportJob;
}

export interface ImportJob {
  job_id: string;
  status: "queued" | "running" | "done" | "failed";
  activity_id: string | null;
  error: string | null;
  detail?: Record<string, unknown> | null;
  filename?: string | null;
}

export interface Me {
  id: string;
  username: string;
  email: string | null;
  is_admin: boolean;
  weight_unit: string;
  week_start: string;
  locale: string;
}

export interface Exercise {
  id: string;
  name: string;
  body_part: string | null;
  equipment: string | null;
  target: string | null;
}

export interface PlannedExercise {
  id: string;
  exercise_id: string;
  exercise_name: string | null;
  target_sets: number;
  target_reps: string | null;
  rest_seconds: number | null;
}

export interface RoutineDay {
  id: string;
  name: string;
  weekday: number | null;
  is_rest_day: boolean;
  exercises: PlannedExercise[];
}

export interface TodayResponse {
  routine: { id: string; name: string; schedule: string } | null;
  day: RoutineDay | null;
  reason: string | null;
}

export interface WorkoutSet {
  id: string;
  exercise_id: string;
  exercise_name: string | null;
  set_type: string;
  weight_kg: number | null;
  reps: number | null;
  rir: number | null;
  rpe: number | null;
  duration_seconds: number | null;
  is_bodyweight: boolean;
  completed_at: string | null;
}

export interface WorkoutSession {
  id: string;
  name: string;
  started_at: string;
  ended_at: string | null;
  notes: string | null;
  total_volume_kg: number | null;
  sets: WorkoutSet[];
}

export interface ActivitySummary {
  id: string;
  name: string | null;
  activity_type: string;
  source: string;
  start_time: string;
  distance_m: number | null;
  total_elapsed_time_s: number | null;
  average_hr: number | null;
  max_hr: number | null;
}

export interface ActivitySet {
  id: string;
  index: number;
  exercise_name: string | null;
  set_type: string | null;
  repetitions: number | null;
  weight_kg: number | null;
  duration_s: number | null;
}

export interface ActivityDetail extends ActivitySummary {
  calories: number | null;
  average_power: number | null;
  elevation_gain_m: number | null;
  tracker_manufacturer: string | null;
  tracker_model: string | null;
  sets: ActivitySet[];
  laps: { index: number; elapsed_time_s: number | null; distance_m: number | null; average_hr: number | null }[];
  streams: Record<string, number>;
}
