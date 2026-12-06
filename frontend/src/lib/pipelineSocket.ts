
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
