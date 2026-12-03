// Centralized backend API client. Every page previously hardcoded the backend
// origin and only /auth/me ever attached an Authorization header — this file
// is the single place that knows the base URL and the current auth token, so
// every request everywhere is both configurable (via VITE_API_BASE_URL) and
// authenticated by default.

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

function authHeaders(): HeadersInit {
  const token = localStorage.getItem("clipify_token");
  return token ? { Authorization: `Bearer ${token}` } : {};
}

function joinUrl(path: string): string {
  return path.startsWith("http") ? path : `${API_BASE_URL}${path.startsWith("/") ? "" : "/"}${path}`;
}

/** A 401 on a request we sent a token with means the login ran out (it lasts 24 hours) or was ended elsewhere. Without this the person
 * saw "Request failed" on every page until they cleared the browser by hand. Sends them to sign in again, once. */
function signInAgainIfExpired(res: Response): void {
  if (res.status !== 401 || !localStorage.getItem("clipify_token")) return;
  if (typeof window === "undefined" || window.location.pathname.startsWith("/login")) return;
  try { localStorage.removeItem("clipify_token"); } catch { /* storage blocked: still redirect */ }
  window.location.assign("/login?expired=1");
}

async function parseErrorDetail(res: Response, fallback: string): Promise<string> {
  try {
    const err = await res.json();
    return err.detail || fallback;
  } catch {
    return fallback;
  }
}

/** JSON request/response, auth header attached automatically. Throws on non-2xx. */
export async function apiFetch<T = unknown>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(joinUrl(path), {
    ...options,
    headers: {
      "Content-Type": "application/json",
      // Explicit (not just fetch's implicit default) because nginx routes on
      // this — a real browser navigation sends "text/html,...", every call
      // through this client sends "application/json", so the backend gets
      // every API call regardless of path without a router-name whitelist
      // that goes stale each time a new router is added (bit twice already).
      "Accept": "application/json",
      ...authHeaders(),
      ...(options.headers || {}),
    },
  });
  if (!res.ok) {
    signInAgainIfExpired(res);
    throw new Error(await parseErrorDetail(res, "Request failed"));
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

/** Same as apiFetch but sends a FormData body (file uploads) — the browser
 * must set its own multipart Content-Type (with the boundary parameter), so
 * this deliberately omits the "application/json" default apiFetch always
 * sends. */
export async function apiFetchForm<T = unknown>(path: string, formData: FormData): Promise<T> {
  const res = await fetch(joinUrl(path), {
    method: "POST",
    headers: {
      "Accept": "application/json",
      ...authHeaders(),
    },
    body: formData,
  });
  if (!res.ok) {
    signInAgainIfExpired(res);
    throw new Error(await parseErrorDetail(res, "Request failed"));
  }
  return res.json();
}

/** Same as apiFetch but returns the raw Blob (audio/video downloads). */
export async function apiFetchBlob(path: string, options: RequestInit = {}): Promise<Blob> {
  const res = await fetch(joinUrl(path), {
    ...options,
    headers: {
      "Content-Type": "application/json",
      "Accept": "application/json",
      ...authHeaders(),
      ...(options.headers || {}),
    },
  });
  if (!res.ok) {
    signInAgainIfExpired(res);
    throw new Error(await parseErrorDetail(res, "Request failed"));
  }
  return res.blob();
}

/** The full URL for browser-navigation redirects (OAuth login) rather than fetch. */
export function apiUrl(path: string): string {
  return joinUrl(path);
}
