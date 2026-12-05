import { useCallback, useEffect, useRef, useState } from "react";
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
interface CreatedClip { project_id: string; title: string; reason?: string; source_start?: number | null; source_end?: number | null }
interface TaskStatusResponse {
  task_id: string;
  status: "PENDING" | "STARTED" | "PROGRESS" | "SUCCESS" | "FAILURE";
  projects: CreatedClip[] | null;
  error: string | null;
  step?: string | null;
  done?: number;
  total?: number;
}
interface UploadGroup { batch: string; file_name: string; created_at: string; clips: CreatedClip[] }

type Phase = "idle" | "uploading" | "analyzing" | "done" | "failed";

/** The job that is running survives leaving the page: the task id is kept here until it finishes. */
const RUNNING_KEY = "clipify_repurpose_task";
const readRunning = (): { task_id: string; file_name: string } | null => {
  try { return JSON.parse(localStorage.getItem(RUNNING_KEY) || "null"); } catch { return null; }
};
const mmss = (s?: number | null) => (s == null ? "" : `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`);
const when = (iso: string) => (iso ? new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "");

const Repurpose = () => {
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [phase, setPhase] = useState<Phase>("idle");
  const [error, setError] = useState("");
  const [clips, setClips] = useState<CreatedClip[]>([]);
  const [progress, setProgress] = useState<{ step: string; done: number; total: number } | null>(null);
  const [history, setHistory] = useState<UploadGroup[] | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const loadHistory = useCallback(() => {
    apiFetch<{ uploads: UploadGroup[] }>("/repurpose/history").then((r) => setHistory(r.uploads)).catch(() => setHistory([]));
  }, []);

  const stopPolling = () => { if (pollRef.current) clearInterval(pollRef.current); pollRef.current = null; };

  const pollStatus = useCallback((taskId: string) => {
    if (pollRef.current) clearInterval(pollRef.current);
    const check = async () => {
      try {
        const s = await apiFetch<TaskStatusResponse>(`/repurpose/task/${taskId}/status`);
        if (s.status === "SUCCESS") {
          stopPolling();
          localStorage.removeItem(RUNNING_KEY);
          setClips(s.projects ?? []);
          setProgress(null);
          setPhase("done");
          loadHistory();
        } else if (s.status === "FAILURE") {
          stopPolling();
          localStorage.removeItem(RUNNING_KEY);
          setError(s.error || "Could not process this video");
          setProgress(null);
          setPhase("failed");
          loadHistory();
        } else if (s.status === "PROGRESS") {
          setProgress({ step: s.step || "Working", done: s.done ?? 0, total: s.total ?? 0 });
          setClips(s.projects ?? []);
        }
      } catch (e: unknown) {
        console.error(e);
      }
    };
    check();
    pollRef.current = setInterval(check, 4000);
  }, [loadHistory]);

  // Coming back to the page: show the clips already made, and pick up a job that is still running.
  useEffect(() => {
    loadHistory();
    const running = readRunning();
    if (running?.task_id) {
      setPhase("analyzing");
      setProgress({ step: `Still working on ${running.file_name || "your video"}`, done: 0, total: 0 });
      pollStatus(running.task_id);
    }
    return stopPolling;
  }, [loadHistory, pollStatus]);

  const handleStart = async () => {
    if (!file) { setError("Choose a video file first."); return; }
    setError("");
    setClips([]);
    setProgress(null);
    setPhase("uploading");
    try {
      const form = new FormData();
      form.append("file", file);
      const upload = await apiFetchForm<UploadResponse>("/repurpose/upload", form);
      setPhase("analyzing");
      setProgress({ step: "Starting", done: 0, total: 0 });
      const started = await apiFetch<StartResponse>("/repurpose/start", {
        method: "POST",
        body: JSON.stringify({ upload_key: upload.upload_key, file_name: file.name }),
      });
      localStorage.setItem(RUNNING_KEY, JSON.stringify({ task_id: started.task_id, file_name: file.name }));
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

  const clipCard = (clip: CreatedClip) => (
    <div key={clip.project_id} className={`${cardClass} flex flex-col gap-2`}>
      <div className="flex items-center gap-2">
        <div className="rounded-lg bg-primary/10 p-2 text-primary shrink-0"><Film size={14} /></div>
        <h3 className="text-sm font-medium line-clamp-2">{clip.title}</h3>
      </div>
      {clip.source_start != null && clip.source_end != null && (
        <p className="text-[11px] text-muted-foreground">From {mmss(clip.source_start)} to {mmss(clip.source_end)} of the original</p>
      )}
      {clip.reason && <p className="text-xs text-muted-foreground line-clamp-2">{clip.reason}</p>}
      <div className="mt-auto flex items-center justify-between gap-2 pt-1">
        <button onClick={() => openClip(clip)} className="flex items-center gap-1.5 text-xs font-medium text-primary hover:underline">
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
  );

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
            <p className="mt-2 text-xs text-muted-foreground">Up to 500MB. A 2-minute video takes about 2 to 4 minutes. You can leave this page: the clips are saved and listed below when you come back.</p>

            <button
              onClick={handleStart}
              disabled={isBusy || !file}
              className="mt-4 flex items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all disabled:opacity-50"
            >
              {phase === "uploading" ? <><Loader2 size={14} className="animate-spin" /> Uploading…</>
                : phase === "analyzing" ? <><Loader2 size={14} className="animate-spin" /> {progress?.step || "Finding highlights"}…</>
                : <><Sparkles size={14} /> Find Highlights</>}
            </button>

            {phase === "analyzing" && progress && progress.total > 0 && (
              <div className="mt-3 h-1.5 w-full max-w-sm overflow-hidden rounded-full bg-secondary">
                <div className="h-full rounded-full bg-primary transition-all" style={{ width: `${Math.round((progress.done / progress.total) * 100)}%` }} />
              </div>
            )}

            {error && (
              <div className="mt-4 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-400 flex items-start gap-2">
                <AlertTriangle size={14} className="shrink-0 mt-0.5" /> {error}
              </div>
            )}
          </div>

          {phase === "analyzing" && clips.length > 0 && (
            <div className="mb-6">
              <h2 className="text-sm font-semibold mb-3">Ready so far ({clips.length})</h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">{clips.map(clipCard)}</div>
            </div>
          )}

          {phase === "done" && clips.length === 0 && (
            <EmptyState icon={Scissors} title="No clips found" description="Try a video with clearer, more distinct spoken segments." />
          )}
          {phase === "done" && clips.length > 0 && (
            <p className="mb-4 text-sm font-medium text-foreground">{clips.length} clip{clips.length > 1 ? "s" : ""} made. They are at the top of the list below and stay there.</p>
          )}

          <div>
            <h2 className="text-sm font-semibold mb-3">Your repurposed clips</h2>
            {history === null ? (
              <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 size={14} className="animate-spin" /> Loading…</p>
            ) : history.length === 0 ? (
              <p className="rounded-xl border border-dashed border-border p-6 text-center text-sm text-muted-foreground">No clips yet. Upload a long video above.</p>
            ) : (
              <div className="flex flex-col gap-6">
                {history.map((g) => (
                  <div key={g.batch}>
                    <p className="mb-2 text-xs text-muted-foreground">
                      {g.batch === "earlier" ? "Earlier clips" : <>From <span className="font-semibold text-foreground">{g.file_name || "an uploaded video"}</span></>}
                      {g.created_at && ` · ${when(g.created_at)}`} · {g.clips.length} clip{g.clips.length > 1 ? "s" : ""}
                    </p>
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">{g.clips.map(clipCard)}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
};

export default Repurpose;
