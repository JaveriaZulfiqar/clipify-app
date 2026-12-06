import { apiFetch } from "./apiClient";
import { startNewProject, type PublishedPlace } from "./projectStore";

interface ReuseInfo {
  project_id: string;
  title: string;
  platform: "youtube" | "facebook" | "both";
  video_platforms: ("youtube" | "facebook")[];
  published: PublishedPlace[];
}

export async function openForReuse(projectId: string, preferPlatform?: string): Promise<void> {
  const info = await apiFetch<ReuseInfo>(`/projects/${projectId}/reuse`);
  const active = (info.video_platforms.find((p) => p === preferPlatform) ?? info.video_platforms[0]) as "youtube" | "facebook";
  startNewProject({
    projectId: info.project_id,
    topic: info.title,
    platform: active === "facebook" ? "Facebook Reels" : "YouTube Shorts",
    projectPlatform: info.platform,
    activePlatform: active,
    reuseOf: { title: info.title, published: info.published },
  });
}

export function describePlaces(places: PublishedPlace[]): string {
  const seen = new Set<string>();
  const parts: string[] = [];
  for (const p of places) {
    const label = `${p.account_name ?? "a disconnected account"} (${p.platform === "facebook" ? "Facebook" : "YouTube"})`;
    if (!seen.has(label)) { seen.add(label); parts.push(label); }
  }
  return parts.join(", ");
}

export function startNextVideo(opts: { topic: string; notes: string; platform: string }): void {
  const active = opts.platform === "facebook" ? "facebook" : "youtube";
  startNewProject({
    topic: opts.topic.slice(0, 200),
    platform: active === "facebook" ? "Facebook Reels" : "YouTube Shorts",
    projectPlatform: active,
    activePlatform: active,
    scriptNotes: opts.notes.slice(0, 1500),
  });
}
