// Single source of truth for in-progress pipeline state, replacing the five
// separate raw localStorage keys (clipify_topic, clipify_platform,
// clipify_tone, clipify_script, clipify_selected_hook) that pages used to
// read/write independently — some never cleared, some cleared immediately,
// no shared shape.
//
// `localId` is a client-generated id, always present, used only to group
// this pipeline run's localStorage record. `projectId` is the real backend
// Project.id from POST /projects (Phase 1) — present once the user has
// created a project via NewProject.tsx, and threaded into /script/generate
// and /voice/generate as project_id so those calls write real version
// history. It stays undefined for the standalone Input/Script/Voice flow
// (no project created), which remains fully usable without one.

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
  // Set by Templates.tsx when starting a project from a template — consumed
  // once by Script/Voice/Video's mount effects the same way `script` is
  // consumed by Voice, so a template's presets flow through the pipeline
  // without the user re-entering them at every stage.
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
  // Raw backend Project.platform ("youtube" | "facebook" | "both") — set at
  // creation, distinct from the `platform` field above which stores a
  // display label ("YouTube Shorts") for a single-platform project only.
  projectPlatform?: "youtube" | "facebook" | "both";
  // Which platform's script/voice/video/thumbnail variant is currently shown
  // across Script/Voice/Video Assembly/Export for a "both" project — the one
  // toggle that follows the user through the whole pipeline instead of each
  // page tracking its own choice independently.
  activePlatform?: "youtube" | "facebook";
  // ISO-ish short code ("en", "es", "hi", …) — see lib/languages.ts. Set by
  // Script.tsx's language picker, read by Voice.tsx so the voiceover matches
  // whatever language the script was actually written in.
  language?: string;
  // Style references chosen in Content Studio (a creator's channel and/or the
  // user's own reference video/image) — sent to /script/generate.
  referenceIds?: string[];
  referenceLabels?: string[];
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

/** Start a fresh pipeline run — used when Input.tsx begins a new topic/URL, or
 * NewProject.tsx creates a real backend project. */
export function startNewProject(initial: Partial<CurrentProject> = {}): CurrentProject {
  const localId = crypto.randomUUID();
  return save({ localId, ...initial });
}

/** Merge new fields into the current project, starting one if none exists yet. */
export function updateCurrentProject(patch: Partial<CurrentProject>): CurrentProject {
  const existing = load();
  return save({ ...(existing ?? { localId: crypto.randomUUID() }), ...patch });
}

export function clearCurrentProject(): void {
  localStorage.removeItem(STORAGE_KEY);
}

/** Returns the current project's id, creating a real backend Project first if
 * one doesn't exist yet. Every entry point into the pipeline (Content Studio,
 * or Script/Voice Engine reached directly via the sidebar, skipping Content
 * Studio) calls this before generating — so a project always exists by the
 * time a later stage needs to gate a "Continue" button or attach an Artifact,
 * regardless of which page the user started from. Previously only
 * NewProject.tsx's explicit form created one, so the sidebar's direct links
 * silently ran the whole pipeline with no project attached. */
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
