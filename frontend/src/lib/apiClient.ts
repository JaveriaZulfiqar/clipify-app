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
      ...authHeaders(),
      ...(options.headers || {}),
    },
  });
  if (!res.ok) {
    throw new Error(await parseErrorDetail(res, "Request failed"));
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

/** Same as apiFetch but returns the raw Blob (audio/video downloads). */
export async function apiFetchBlob(path: string, options: RequestInit = {}): Promise<Blob> {
  const res = await fetch(joinUrl(path), {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(),
      ...(options.headers || {}),
    },
  });
  if (!res.ok) {
    throw new Error(await parseErrorDetail(res, "Request failed"));
  }
  return res.blob();
}

/** The full URL for browser-navigation redirects (OAuth login) rather than fetch. */
export function apiUrl(path: string): string {
  return joinUrl(path);
}
