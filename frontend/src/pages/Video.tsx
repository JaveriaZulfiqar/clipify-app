import { useState, useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { Film, Sliders, Loader2, CheckCircle2, Download, Sparkles, AlertTriangle, FolderOpen } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { apiFetch, apiFetchBlob } from "@/lib/apiClient";
import { getCurrentProject, updateCurrentProject } from "@/lib/projectStore";

const cardClass = "rounded-xl border border-border bg-card p-6";
const labelClass = "text-sm font-medium text-foreground mb-2 block";

type JobStatus = "pending" | "running" | "paused" | "awaiting_feedback" | "failed" | "complete";

interface StatusResponse {
  job_id: string;
  status: JobStatus;
  current_stage: string;
}

interface Artifact {
  id: string;
  stage: string;
  type: "script" | "voice" | "video";
  version_number: number;
  created_at: string;
}

const STAGE_LABEL: Record<string, string> = {
  input: "Waiting to start",
  script: "Script stage",
  voice: "Voice stage",
  assembly: "Assembling video (transcribing, composing scenes, rendering)",
  editing: "Editing",
  visual_improvement: "Applying visual effects",
  done: "Done",
};

const Video = () => {
  const project = getCurrentProject();
  // Set by Templates.tsx — read once as the initial value (useState
  // initializers only run on first render) rather than defaulting to the
  // same flat 0/1/1/true every time.
  const [brightness, setBrightness] = useState(() => project?.brightness ?? 0);
  const [contrast, setContrast] = useState(() => project?.contrast ?? 1);
  const [saturation, setSaturation] = useState(() => project?.saturation ?? 1);
  const [zoom, setZoom] = useState(() => project?.zoom ?? true);
  const [jobId, setJobId] = useState<string | null>(null);
  const [status, setStatus] = useState<StatusResponse | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [videoUrl, setVideoUrl] = useState("");
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => () => { if (pollRef.current) clearInterval(pollRef.current); }, []);

  useEffect(() => {
    // Consumed once above — clear so a later unrelated visit doesn't
    // silently reapply a stale template's visual settings.
    if (project?.brightness !== undefined || project?.contrast !== undefined || project?.saturation !== undefined || project?.zoom !== undefined) {
      updateCurrentProject({ brightness: undefined, contrast: undefined, saturation: undefined, zoom: undefined });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const startAssembly = async () => {
    if (!project?.projectId) { setError("Start or open a project first — video assembly needs one to attach to."); return; }
    setError("");
    setVideoUrl("");
    setSubmitting(true);
    try {
      const res = await apiFetch<{ job_id: string; task_id: string; status: string }>("/video/assemble", {
        method: "POST",
        body: JSON.stringify({ project_id: project.projectId, brightness, contrast, saturation, zoom }),
      });
      setJobId(res.job_id);
      setStatus({ job_id: res.job_id, status: "pending", current_stage: "assembly" });
      pollRef.current = setInterval(() => pollStatus(res.job_id), 5000);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not start video assembly");
    } finally {
      setSubmitting(false);
    }
  };

  const pollStatus = async (id: string) => {
    try {
      const s = await apiFetch<StatusResponse>(`/video/${id}/status`);
      setStatus(s);
      if (s.status === "complete" || s.status === "failed") {
        if (pollRef.current) clearInterval(pollRef.current);
        if (s.status === "complete") await loadResult(id);
      }
    } catch (e: unknown) {
      // Transient poll failure — keep trying rather than aborting the whole flow.
      console.error(e);
    }
  };

  const loadResult = async (id: string) => {
    if (!project?.projectId) return;
    try {
      const versions = await apiFetch<Artifact[]>(`/projects/${project.projectId}/versions`);
      const latest = versions.filter((a) => a.type === "video").sort((a, b) => b.version_number - a.version_number)[0];
      if (!latest) return;
      const blob = await apiFetchBlob(`/projects/${project.projectId}/versions/${latest.id}/download`);
      setVideoUrl(URL.createObjectURL(blob));
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Video finished but could not be loaded for preview");
    }
  };

  const handleDownload = () => {
    if (!videoUrl) return;
    const a = document.createElement("a");
    a.href = videoUrl;
    a.download = "clipify-reel.mp4";
    a.click();
  };

  return (
    <DashboardLayout>
      <div className="mx-auto max-w-4xl px-6 py-8">
        <div className="relative overflow-hidden mb-8">
          <div className="absolute -top-4 -left-4 w-24 h-24 bg-primary/20 rounded-full blur-2xl" />
          <h1 className="relative text-3xl font-bold bg-gradient-to-r from-primary to-emerald-300 bg-clip-text text-transparent">
            Video Assembly
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            Turns your project's latest voiceover into a captioned, faceless reel.
          </p>
        </div>

        {!project?.projectId && (
          <div className="mb-6 rounded-lg border border-primary/30 bg-primary/5 p-4 text-sm text-foreground flex items-center gap-3">
            <FolderOpen size={16} className="text-primary shrink-0" />
            No project selected. <Link to="/new-project" className="text-primary hover:underline">Create one</Link> and generate a voiceover first.
          </div>
        )}

        <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-4 text-sm text-amber-200/90 flex items-start gap-3 mb-6">
          <AlertTriangle size={16} className="shrink-0 mt-0.5" />
          <span>
            Video rendering runs on CPU and can take several minutes, even for a short script — this page polls for
            progress rather than making you wait on a spinner. Feel free to navigate away; come back and check
            version history later.
          </span>
        </div>

        <div className={`${cardClass} border-t-2 border-t-primary/50`}>
          <div className="flex items-center gap-3 mb-5">
            <div className="rounded-lg bg-primary/10 p-2 text-primary"><Sliders size={16} /></div>
            <h2 className="text-base font-semibold">Visual Settings</h2>
          </div>
          <div className="flex flex-col gap-5">
            <div>
              <div className="flex justify-between mb-2">
                <span className={labelClass}>Brightness</span>
                <span className="text-sm text-primary">{brightness.toFixed(2)}</span>
              </div>
              <input type="range" min="-0.3" max="0.3" step="0.01" value={brightness}
                onChange={(e) => setBrightness(Number(e.target.value))}
                className="w-full h-2 rounded-lg appearance-none cursor-pointer accent-primary" />
            </div>
            <div>
              <div className="flex justify-between mb-2">
                <span className={labelClass}>Contrast</span>
                <span className="text-sm text-primary">{contrast.toFixed(2)}</span>
              </div>
              <input type="range" min="0.7" max="1.5" step="0.01" value={contrast}
                onChange={(e) => setContrast(Number(e.target.value))}
                className="w-full h-2 rounded-lg appearance-none cursor-pointer accent-primary" />
            </div>
            <div>
              <div className="flex justify-between mb-2">
                <span className={labelClass}>Saturation</span>
                <span className="text-sm text-primary">{saturation.toFixed(2)}</span>
              </div>
              <input type="range" min="0" max="2" step="0.01" value={saturation}
                onChange={(e) => setSaturation(Number(e.target.value))}
                className="w-full h-2 rounded-lg appearance-none cursor-pointer accent-primary" />
            </div>
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-foreground">Subtle zoom on scenes</span>
              <button
                onClick={() => setZoom(!zoom)}
                className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors cursor-pointer ${zoom ? "bg-primary" : "bg-secondary"}`}
              >
                <span className={`inline-block h-4 w-4 rounded-full bg-white transform transition-transform ${zoom ? "translate-x-6" : "translate-x-1"}`} />
              </button>
            </div>
          </div>
        </div>

        <div className="mt-6">
          <button
            onClick={startAssembly}
            disabled={submitting || !project?.projectId || (status?.status === "pending" || status?.status === "running")}
            className="relative w-full overflow-hidden flex items-center justify-center gap-2 rounded-lg bg-primary px-4 py-3 text-sm font-semibold text-primary-foreground shadow-md shadow-primary/30 hover:brightness-110 active:scale-[0.99] transition-all disabled:opacity-50 before:absolute before:inset-0 before:bg-gradient-to-b before:from-white/15 before:to-transparent before:pointer-events-none"
          >
            {submitting ? <><Loader2 size={14} className="animate-spin" /> Starting…</>
              : status?.status === "pending" || status?.status === "running"
              ? <><Loader2 size={14} className="animate-spin" /> Rendering…</>
              : <><Film size={14} /> Assemble Video <Sparkles size={14} /></>}
          </button>
        </div>

        {error && (
          <div className="mt-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">{error}</div>
        )}

        {status && (
          <div className={`${cardClass} mt-6`}>
            <div className="flex items-center gap-3">
              {status.status === "complete" ? (
                <CheckCircle2 size={16} className="text-primary" />
              ) : status.status === "failed" ? (
                <AlertTriangle size={16} className="text-red-400" />
              ) : (
                <Loader2 size={16} className="text-primary animate-spin" />
              )}
              <div>
                <p className="text-sm font-medium">
                  {status.status === "complete" ? "Video ready"
                    : status.status === "failed" ? "Rendering failed"
                    : STAGE_LABEL[status.current_stage] ?? status.current_stage}
                </p>
                <p className="text-xs text-muted-foreground">Job {jobId}</p>
              </div>
            </div>
          </div>
        )}

        {videoUrl && (
          <div className={`${cardClass} mt-6 border-t-2 border-t-primary`}>
            <video controls className="w-full rounded-lg max-h-[70vh]" src={videoUrl} />
            <div className="flex flex-wrap gap-3 mt-4">
              <button
                onClick={handleDownload}
                className="flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all"
              >
                <Download size={13} /> Download MP4
              </button>
              <Link
                to="/export"
                className="flex items-center gap-2 rounded-lg border border-border bg-card px-4 py-2 text-xs text-foreground hover:bg-secondary active:scale-95 transition-all"
              >
                Export other formats →
              </Link>
              <Link
                to="/publish"
                className="flex items-center gap-2 rounded-lg border border-border bg-card px-4 py-2 text-xs text-foreground hover:bg-secondary active:scale-95 transition-all"
              >
                Publish →
              </Link>
            </div>
          </div>
        )}
      </div>
    </DashboardLayout>
  );
};

export default Video;
