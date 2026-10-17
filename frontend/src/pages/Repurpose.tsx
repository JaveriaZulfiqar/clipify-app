import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Scissors, Upload, Loader2, Film, Send, FolderOpen, AlertTriangle, Sparkles } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState } from "@/components/EmptyState";
import { apiFetch, apiFetchForm } from "@/lib/apiClient";
import { startNewProject } from "@/lib/projectStore";

const cardClass = "rounded-xl border border-border bg-card p-6";

interface UploadResponse { upload_key: string }
interface StartResponse { task_id: string; status: string }
interface CreatedClip { project_id: string; title: string }
interface TaskStatusResponse {
  task_id: string;
  status: "PENDING" | "STARTED" | "SUCCESS" | "FAILURE";
  projects: CreatedClip[] | null;
  error: string | null;
}

type Phase = "idle" | "uploading" | "analyzing" | "done" | "failed";

const Repurpose = () => {
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [phase, setPhase] = useState<Phase>("idle");
  const [error, setError] = useState("");
  const [clips, setClips] = useState<CreatedClip[]>([]);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const pollStatus = (taskId: string) => {
    pollRef.current = setInterval(async () => {
      try {
        const s = await apiFetch<TaskStatusResponse>(`/repurpose/task/${taskId}/status`);
        if (s.status === "SUCCESS") {
          if (pollRef.current) clearInterval(pollRef.current);
          setClips(s.projects ?? []);
          setPhase("done");
        } else if (s.status === "FAILURE") {
          if (pollRef.current) clearInterval(pollRef.current);
          setError(s.error || "Could not process this video");
          setPhase("failed");
        }
      } catch (e: unknown) {
        console.error(e);
      }
    }, 6000);
  };

  const handleStart = async () => {
    if (!file) { setError("Choose a video file first."); return; }
    setError("");
    setClips([]);
    setPhase("uploading");
    try {
      const form = new FormData();
      form.append("file", file);
      const upload = await apiFetchForm<UploadResponse>("/repurpose/upload", form);
      setPhase("analyzing");
      const started = await apiFetch<StartResponse>("/repurpose/start", {
        method: "POST",
        body: JSON.stringify({ upload_key: upload.upload_key }),
      });
      pollStatus(started.task_id);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not start processing this video");
      setPhase("failed");
    }
  };

  const openClip = (clip: CreatedClip) => {
    startNewProject({ projectId: clip.project_id, topic: clip.title, projectPlatform: "youtube", activePlatform: "youtube" });
    navigate(`/projects/${clip.project_id}/versions`);
  };

  const publishClip = (clip: CreatedClip) => {
    startNewProject({ projectId: clip.project_id, topic: clip.title, projectPlatform: "youtube", activePlatform: "youtube" });
    navigate("/publish");
  };

  const isBusy = phase === "uploading" || phase === "analyzing";

  return (
    <DashboardLayout>
      <div className="flex h-full flex-col">
        <PageHeader
          icon={Scissors}
          title="Repurpose"
          subtitle="Upload a long-form video — get back a handful of auto-extracted, captioned shorts to review"
        />

        <div className="flex-1 overflow-y-auto px-6 py-5 animate-in fade-in slide-in-from-bottom-1 duration-300">
          <div className={`${cardClass} border-t-2 border-t-primary/50 mb-6`}>
            <div className="flex items-center gap-3 mb-4">
              <div className="rounded-lg bg-primary/10 p-2 text-primary"><Upload size={16} /></div>
              <h2 className="text-sm font-semibold">Upload a long-form video</h2>
            </div>
            <input
              type="file"
              accept="video/*"
              disabled={isBusy}
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground file:mr-3 file:rounded-md file:border-0 file:bg-primary file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-primary-foreground disabled:opacity-50"
            />
            <p className="mt-2 text-xs text-muted-foreground">Up to 500MB. Longer uploads take longer to transcribe and process — feel free to leave this tab open and check back.</p>

            <button
              onClick={handleStart}
              disabled={isBusy || !file}
              className="mt-4 flex items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all disabled:opacity-50"
            >
              {phase === "uploading" ? <><Loader2 size={14} className="animate-spin" /> Uploading…</>
                : phase === "analyzing" ? <><Loader2 size={14} className="animate-spin" /> Finding highlights…</>
                : <><Sparkles size={14} /> Find Highlights</>}
            </button>

            {error && (
              <div className="mt-4 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-400 flex items-start gap-2">
                <AlertTriangle size={14} className="shrink-0 mt-0.5" /> {error}
              </div>
            )}
          </div>

          {phase === "done" && (
            clips.length === 0 ? (
              <EmptyState icon={Scissors} title="No clips found" description="Try a video with clearer, more distinct spoken segments." />
            ) : (
              <div>
                <h2 className="text-sm font-semibold mb-3">{clips.length} clip{clips.length > 1 ? "s" : ""} extracted</h2>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                  {clips.map((clip) => (
                    <div key={clip.project_id} className={`${cardClass} flex flex-col gap-3`}>
                      <div className="flex items-center gap-2">
                        <div className="rounded-lg bg-primary/10 p-2 text-primary shrink-0"><Film size={14} /></div>
                        <h3 className="text-sm font-medium truncate">{clip.title}</h3>
                      </div>
                      <div className="mt-auto flex items-center justify-between gap-2">
                        <button
                          onClick={() => openClip(clip)}
                          className="flex items-center gap-1.5 text-xs font-medium text-primary hover:underline"
                        >
                          <FolderOpen size={12} /> Preview
                        </button>
                        <button
                          onClick={() => publishClip(clip)}
                          className="flex items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all"
                        >
                          <Send size={12} /> Publish
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )
          )}
        </div>
      </div>
    </DashboardLayout>
  );
};

export default Repurpose;
