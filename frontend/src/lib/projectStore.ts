
import { apiFetch } from "./apiClient";

export interface CurrentProject {
  localId: string;
  projectId?: string;
  topic?: string;
  platform?: string;
  tone?: string;
  speed?: string;
  script?: string;
  selectedHook?: string;
  style?: string;
  duration?: string;
  voiceGender?: string;
  voicePitch?: string;
  voiceSpeed?: string;
  bgMusic?: boolean;
  musicStyle?: string;
  brightness?: number;
  contrast?: number;
  saturation?: number;
  zoom?: boolean;
  projectPlatform?: "youtube" | "facebook" | "both";
  activePlatform?: "youtube" | "facebook";
  language?: string;
  referenceIds?: string[];
  referenceLabels?: string[];
  reuseOf?: { title: string; published: PublishedPlace[] };
  scriptNotes?: string;
  videoLook?: VideoLook;
}

export interface VideoLook {
  captionStyle?: "bold" | "classic";
  captionPosition?: "top" | "middle" | "bottom";
  captionFont?: string;
  transition?: "none" | "crossfade";
  sfx?: string;
}

export function templateExtras(t: {
  script_format?: string | null; caption_style?: string | null; caption_position?: string | null; caption_font?: string | null;
  transition?: string | null; sfx?: string | null;
}): Partial<CurrentProject> {
  const out: Partial<CurrentProject> = {};
  if (t.script_format) out.scriptNotes = t.script_format;
  const look: VideoLook = {};
  if (t.caption_style === "bold" || t.caption_style === "classic") look.captionStyle = t.caption_style;
  if (t.caption_position === "top" || t.caption_position === "middle" || t.caption_position === "bottom") look.captionPosition = t.caption_position;
  if (t.caption_font) look.captionFont = t.caption_font;
  if (t.transition === "none" || t.transition === "crossfade") look.transition = t.transition;
  if (t.sfx && t.sfx !== "none") look.sfx = t.sfx;
  if (Object.keys(look).length) out.videoLook = look;
  return out;
}

export interface PublishedPlace {
  platform: string;
  account_id: string | null;
  account_name: string | null;
  external_url: string | null;
  published_at: string | null;
}

const STORAGE_KEY = "clipify_current_project";

function load(): CurrentProject | null {
  const raw = localStorage.getItem(STORAGE_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as CurrentProject;
  } catch {
    return null;
  }
}

function save(project: CurrentProject): CurrentProject {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(project));
  return project;
}

export function getCurrentProject(): CurrentProject | null {
  return load();
}

export function startNewProject(initial: Partial<CurrentProject> = {}): CurrentProject {
  const localId = crypto.randomUUID();
  return save({ localId, ...initial });
}

export function updateCurrentProject(patch: Partial<CurrentProject>): CurrentProject {
  const existing = load();
  return save({ ...(existing ?? { localId: crypto.randomUUID() }), ...patch });
}

export function clearCurrentProject(): void {
  localStorage.removeItem(STORAGE_KEY);
}

export async function ensureProjectId(defaultTitle: string, platformLabel?: string): Promise<string> {
  const existing = load();
  if (existing?.projectId) return existing.projectId;

  const platform = platformLabel === "Facebook Reels" ? "facebook" : "youtube";
  const title = defaultTitle.trim().slice(0, 120) || "Untitled Project";
  const project = await apiFetch<{ id: string; title: string; platform: string }>("/projects", {
    method: "POST",
    body: JSON.stringify({ title, platform }),
  });
  updateCurrentProject({ projectId: project.id });
  return project.id;
}
