
export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

function authHeaders(): HeadersInit {
  const token = localStorage.getItem("clipify_token");
  return token ? { Authorization: `Bearer ${token}` } : {};
}

function joinUrl(path: string): string {
  return path.startsWith("http") ? path : `${API_BASE_URL}${path.startsWith("/") ? "" : "/"}${path}`;
}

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

export async function apiFetch<T = unknown>(path: string, options: RequestInit = {}): Promise<T> {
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
  if (res.status === 204) return undefined as T;
  return res.json();
}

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

export function apiUrl(path: string): string {
  return joinUrl(path);
}
