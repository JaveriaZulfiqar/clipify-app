import { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import {
  FileText, Mic, Film, CheckCircle2, Circle, Loader2, ArrowRight, AlertTriangle, Workflow,
} from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { PageHeader } from "@/components/PageHeader";
import { apiFetch, apiFetchBlob } from "@/lib/apiClient";
import { updateCurrentProject } from "@/lib/projectStore";
import { VideoVersionCard } from "@/components/VideoVersionCard";

const cardClass = "rounded-xl border border-border bg-card p-5";

interface ProjectResponse {
  id: string;
  title: string;
  platform: string;
}

interface ArtifactSummary {
  id: string;
  version_number: number;
  storage_url: string;
  artifact_metadata: Record<string, unknown> | null;
  created_at: string;
}

interface StageState {
  latest: ArtifactSummary | null;
  version_count: number;
}

interface PipelineState {
  job_id: string;
  project_id: string;
  current_stage: string;
  status: string;
  stages: Record<"script" | "voice" | "assembly", StageState>;
}

type StageKey = "script" | "voice" | "assembly" | "done";

const STAGES: { key: StageKey; label: string; icon: typeof FileText; route: string }[] = [
  { key: "script", label: "Script", icon: FileText, route: "/script" },
  { key: "voice", label: "Voice", icon: Mic, route: "/voice" },
  { key: "assembly", label: "Video Assembly", icon: Film, route: "/video" },
  { key: "done", label: "Done", icon: CheckCircle2, route: "/projects" },
];

function stageSubtitle(key: StageKey, stage: StageState | undefined): string {
  if (!stage?.latest) return "Not started yet";
  const meta = stage.latest.artifact_metadata ?? {};
  if (key === "script") {
    const style = meta.style as string | undefined;
    return `v${stage.latest.version_number} · ${style ?? "generated"} · ${stage.version_count} version${stage.version_count === 1 ? "" : "s"}`;
  }
  if (key === "voice") {
    const tone = meta.tone as string | undefined;
    return `v${stage.latest.version_number} · ${tone ?? "generated"} · ${stage.version_count} version${stage.version_count === 1 ? "" : "s"}`;
  }
  return `v${stage.latest.version_number} · ${stage.version_count} version${stage.version_count === 1 ? "" : "s"}`;
}

const Pipeline = () => {
  const { projectId } = useParams<{ projectId: string }>();
  const [project, setProject] = useState<ProjectResponse | null>(null);
  const [state, setState] = useState<PipelineState | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [advancing, setAdvancing] = useState<StageKey | null>(null);

  const load = async () => {
    if (!projectId) return;
    try {
      const [proj, pipe] = await Promise.all([
        apiFetch<ProjectResponse>(`/projects/${projectId}`),
        apiFetch<PipelineState>(`/pipeline/by-project/${projectId}`),
      ]);
      setProject(proj);
      setState(pipe);
      updateCurrentProject({
        projectId: proj.id,
        platform: proj.platform === "youtube" ? "YouTube Shorts" : "Facebook Reels",
      });

      // Restore the actual script text (not just the projectId) so opening
      // Script/Voice Studio from here resumes with real content instead of
      // blank fields — previously only the id was carried over, so "reopening"
      // a project left mid-way looked like it had lost everything.
      const scriptArtifact = pipe.stages.script?.latest;
      if (scriptArtifact) {
        try {
          const meta = scriptArtifact.artifact_metadata as { topic?: string } | null;
          const blob = await apiFetchBlob(`/projects/${proj.id}/versions/${scriptArtifact.id}/download`);
          const text = await blob.text();
          updateCurrentProject({ topic: meta?.topic, script: text });
        } catch { /* non-critical — versions page still has the raw download */ }
      }
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not load pipeline");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  const handleAdvance = async (toStage: StageKey) => {
    if (!state) return;
    setAdvancing(toStage);
    setError("");
    try {
      const updated = await apiFetch<PipelineState>(`/pipeline/${state.job_id}/advance`, {
        method: "POST",
        body: JSON.stringify({ to_stage: toStage }),
      });
      setState(updated);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not advance pipeline");
    } finally {
      setAdvancing(null);
    }
  };

  const stageIndex = (key: StageKey) => STAGES.findIndex((s) => s.key === key);
  const currentIndex = state ? stageIndex(state.current_stage as StageKey) : -1;

  return (
    <DashboardLayout>
      <div className="flex h-full flex-col">
        <PageHeader
          icon={Workflow}
          title={project ? project.title : "Pipeline"}
          subtitle="Watch the video, change it, publish it again, or go back to any step"
        />

        <div className="flex-1 overflow-y-auto px-6 py-5 animate-in fade-in slide-in-from-bottom-1 duration-300">
        {loading && (
          <div className="flex items-center gap-2 text-sm text-muted-foreground py-12 justify-center">
            <Loader2 size={16} className="animate-spin" /> Loading pipeline…
          </div>
        )}

        {error && (
          <div className="mb-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400 flex items-center gap-2">
            <AlertTriangle size={14} className="shrink-0" /> {error}
          </div>
        )}

        {/* The finished video comes first: reopening a project used to show only the steps, with no way to see the video. */}
        {!loading && state && projectId && state.stages.assembly?.latest && (
          <section className="mb-6">
            <h2 className="mb-3 text-sm font-semibold">Your video</h2>
            <VideoVersionCard projectId={projectId} projectTitle={project?.title ?? "clipify"} artifactId={state.stages.assembly.latest.id}
              versionNumber={state.stages.assembly.latest.version_number} storageUrl={state.stages.assembly.latest.storage_url}
              createdAt={state.stages.assembly.latest.created_at} latest />
            {state.stages.assembly.version_count > 1 && (
              <Link to={`/projects/${projectId}/versions`} className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline">
                See all {state.stages.assembly.version_count} video versions <ArrowRight size={12} />
              </Link>
            )}
          </section>
        )}

        {!loading && state && (
          <div className="flex flex-col gap-4">
            {state.stages.assembly?.latest && <h2 className="-mb-1 text-sm font-semibold">Steps</h2>}
            {STAGES.filter((s) => s.key !== "done").map((s, i) => {
              const stageState = state.stages[s.key];
              const isCurrent = state.current_stage === s.key;
              const isDone = currentIndex > i;
              const isLocked = currentIndex < i && !stageState?.latest;
              const Icon = s.icon;
              const nextStage = STAGES[i + 1]?.key;

              return (
                <div
                  key={s.key}
                  className={`${cardClass} ${isCurrent ? "border-t-2 border-t-primary" : ""} flex items-center justify-between gap-4 flex-wrap`}
                >
                  <div className="flex items-center gap-4 min-w-0">
                    <div className={`rounded-lg p-2.5 ${isDone ? "bg-primary/15 text-primary" : isCurrent ? "bg-primary/10 text-primary" : "bg-secondary text-muted-foreground"}`}>
                      {isDone ? <CheckCircle2 size={18} /> : <Icon size={18} />}
                    </div>
                    <div className="min-w-0">
                      <p className="text-sm font-semibold flex items-center gap-2">
                        {s.label}
                        {isCurrent && <span className="text-[10px] rounded-full bg-primary/15 text-primary px-2 py-0.5 font-medium">Current stage</span>}
                      </p>
                      <p className="text-xs text-muted-foreground mt-0.5">{stageSubtitle(s.key, stageState)}</p>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <Link
                      to={s.route}
                      className="rounded-lg border border-border px-3 py-2 text-xs font-medium hover:bg-secondary transition-colors flex items-center gap-1.5"
                    >
                      {stageState?.latest ? "Open & regenerate" : "Start"} <ArrowRight size={12} />
                    </Link>
                    {nextStage && stageState?.latest && (
                      <button
                        onClick={() => handleAdvance(nextStage)}
                        disabled={advancing === nextStage}
                        className="rounded-lg bg-primary px-3 py-2 text-xs font-semibold text-primary-foreground hover:brightness-110 transition-all disabled:opacity-50 flex items-center gap-1.5"
                      >
                        {advancing === nextStage ? <Loader2 size={12} className="animate-spin" /> : <CheckCircle2 size={12} />}
                        Advance to {STAGES[i + 1].label}
                      </button>
                    )}
                  </div>
                </div>
              );
            })}

            <div className={`${cardClass} flex items-center gap-4 ${state.current_stage === "done" ? "border-t-2 border-t-primary" : "opacity-60"}`}>
              <div className={`rounded-lg p-2.5 ${state.current_stage === "done" ? "bg-primary/15 text-primary" : "bg-secondary text-muted-foreground"}`}>
                <CheckCircle2 size={18} />
              </div>
              <div>
                <p className="text-sm font-semibold">Done</p>
                <p className="text-xs text-muted-foreground mt-0.5">
                  {state.current_stage === "done" ? "Pipeline complete — see full version history in Projects." : "Reached once video assembly is approved"}
                </p>
              </div>
              {state.current_stage === "done" && (
                <Link to={`/projects/${projectId}/versions`} className="ml-auto rounded-lg border border-border px-3 py-2 text-xs font-medium hover:bg-secondary transition-colors flex items-center gap-1.5">
                  View versions <ArrowRight size={12} />
                </Link>
              )}
            </div>
          </div>
        )}
        </div>
      </div>
    </DashboardLayout>
  );
};

export default Pipeline;
