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

export interface CurrentProject {
  localId: string;
  projectId?: string;
  topic?: string;
  platform?: string;
  tone?: string;
  speed?: string;
  script?: string;
  selectedHook?: string;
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
