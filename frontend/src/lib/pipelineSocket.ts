// Live "what's happening right now" text for a running pipeline job, fed by
// the backend's Redis-pub/sub-backed WebSocket (see backend/app/routers/ws.py).
// Purely additive — Video.tsx's existing status polling stays the source of
// truth for "is it done yet"; this only supplies a nicer in-progress message
// while the poll loop waits. If the socket never connects (blocked network,
// browser quirk, server hiccup), the page falls back to its existing rotating
// placeholder text with no functional loss.

import { API_BASE_URL } from "./apiClient";

export interface PipelineProgressEvent {
  stage: string;
  message: string;
}

function wsBaseUrl(): string {
  if (API_BASE_URL) return API_BASE_URL.replace(/^http/, "ws");
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}`;
}

/** Opens a socket for this job's live progress; returns a cleanup function.
 * Silently no-ops (returns a no-op cleanup) if there's no auth token or the
 * browser can't construct a WebSocket — the polling fallback covers it. */
export function openPipelineSocket(jobId: string, onMessage: (event: PipelineProgressEvent) => void): () => void {
  const token = localStorage.getItem("clipify_token");
  if (!token) return () => {};

  let ws: WebSocket | null = null;
  try {
    ws = new WebSocket(`${wsBaseUrl()}/ws/pipeline/${jobId}?token=${encodeURIComponent(token)}`);
    ws.onmessage = (ev) => {
      try {
        onMessage(JSON.parse(ev.data));
      } catch {
        // Malformed payload — ignore, next message may be fine.
      }
    };
    // No onerror/onclose handling beyond letting the socket die quietly —
    // the caller's existing polling loop remains the real status source.
  } catch {
    return () => {};
  }

  return () => ws?.close();
}
