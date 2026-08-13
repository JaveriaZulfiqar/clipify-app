import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Crop, Loader2, Download, Image as ImageIcon, FolderOpen, Sparkles, FileText, Music } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { apiFetch, apiFetchBlob } from "@/lib/apiClient";
import { getCurrentProject } from "@/lib/projectStore";

const cardClass = "rounded-xl border border-border bg-card p-6";
const inputClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary";

interface ArtifactSummary {
  id: string;
  stage: string;
  type: "script" | "voice" | "video" | "thumbnail";
  version_number: number;
}

interface ExportTaskStatus {
  task_id: string;
  status: "PENDING" | "STARTED" | "SUCCESS" | "FAILURE";
  artifact_id?: string | null;
  error?: string | null;
}

const ASPECT_LABELS: Record<string, string> = { "1:1": "Square (Instagram feed)", "16:9": "Landscape (YouTube long-form)" };

const Export = () => {
  const project = getCurrentProject();
  const [aspectRatio, setAspectRatio] = useState("1:1");
  const [exporting, setExporting] = useState(false);
  const [exportStatus, setExportStatus] = useState<ExportTaskStatus | null>(null);
  const [exportError, setExportError] = useState("");
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const [prompt, setPrompt] = useState("");
  const [thumbLoading, setThumbLoading] = useState(false);
  const [thumbUrl, setThumbUrl] = useState("");
  const [thumbError, setThumbError] = useState("");

  useEffect(() => () => { if (pollRef.current) clearInterval(pollRef.current); }, []);

  const pollExportTask = async (taskId: string) => {
    try {
      const s = await apiFetch<ExportTaskStatus>(`/export/task/${taskId}/status`);
      setExportStatus(s);
      if (s.status === "SUCCESS" || s.status === "FAILURE") {
        if (pollRef.current) clearInterval(pollRef.current);
      }
    } catch (e: unknown) { console.error(e); }
  };

  const handleExportVariant = async () => {
    if (!project?.projectId) { setExportError("Open a project with an assembled video first."); return; }
    setExportError("");
    setExportStatus(null);
    setExporting(true);
    try {
      const res = await apiFetch<{ task_id: string; status: string }>("/export/video-variant", {
        method: "POST",
        body: JSON.stringify({ project_id: project.projectId, aspect_ratio: aspectRatio }),
      });
      setExportStatus({ task_id: res.task_id, status: "PENDING" });
      pollRef.current = setInterval(() => pollExportTask(res.task_id), 3000);
    } catch (e: unknown) {
      setExportError(e instanceof Error ? e.message : "Could not start export");
    } finally {
      setExporting(false);
    }
  };

  const handleDownloadExport = async () => {
    if (!project?.projectId || !exportStatus?.artifact_id) return;
    try {
      const blob = await apiFetchBlob(`/projects/${project.projectId}/versions/${exportStatus.artifact_id}/download`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `clipify-${aspectRatio.replace(":", "x")}.mp4`;
      a.click();
    } catch (e: unknown) {
      setExportError(e instanceof Error ? e.message : "Could not download export");
    }
  };

  const handleGenerateThumbnail = async () => {
    if (!project?.projectId) { setThumbError("Open a project first."); return; }
    if (!prompt.trim()) { setThumbError("Describe the thumbnail you want."); return; }
    setThumbError("");
    setThumbLoading(true);
    try {
      const res = await apiFetch<{ artifact_id: string; preview_url: string }>("/export/thumbnail", {
        method: "POST",
        body: JSON.stringify({ project_id: project.projectId, prompt }),
      });
      setThumbUrl(res.preview_url);
    } catch (e: unknown) {
      setThumbError(e instanceof Error ? e.message : "Could not generate thumbnail");
    } finally {
      setThumbLoading(false);
    }
  };

  const downloadLatest = async (type: "script" | "voice") => {
    if (!project?.projectId) return;
    try {
      const versions = await apiFetch<ArtifactSummary[]>(`/projects/${project.projectId}/versions`);
      const latest = versions.filter((a) => a.type === type).sort((a, b) => b.version_number - a.version_number)[0];
      if (!latest) { setExportError(`No ${type} generated yet for this project.`); return; }
      const blob = await apiFetchBlob(`/projects/${project.projectId}/versions/${latest.id}/download`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = type === "script" ? "clipify-script.txt" : "clipify-voiceover.mp3";
      a.click();
    } catch (e: unknown) {
      setExportError(e instanceof Error ? e.message : `Could not download ${type}`);
    }
  };

  return (
    <DashboardLayout>
      <div className="mx-auto max-w-3xl px-6 py-8">
        <div className="relative overflow-hidden mb-8">
          <div className="absolute -top-4 -left-4 w-24 h-24 bg-primary/20 rounded-full blur-2xl" />
          <h1 className="relative text-3xl font-bold bg-gradient-to-r from-primary to-emerald-300 bg-clip-text text-transparent">
            Export
          </h1>
          <p className="text-sm text-muted-foreground mt-1">Cross-posting formats, a generated thumbnail, and the raw script/audio.</p>
        </div>

        {!project?.projectId && (
          <div className="mb-6 rounded-lg border border-primary/30 bg-primary/5 p-4 text-sm text-foreground flex items-center gap-3">
            <FolderOpen size={16} className="text-primary shrink-0" />
            No project selected. <Link to="/projects" className="text-primary hover:underline ml-1">Open one</Link> first.
          </div>
        )}

        {/* Quick downloads */}
        <div className={`${cardClass} border-t-2 border-t-primary/50 mb-6`}>
          <div className="flex items-center gap-3 mb-4">
            <div className="rounded-lg bg-primary/10 p-2 text-primary"><FileText size={16} /></div>
            <h2 className="text-base font-semibold">Script &amp; Audio</h2>
          </div>
          <div className="flex gap-3">
            <button onClick={() => downloadLatest("script")} className="flex items-center gap-2 rounded-lg border border-border bg-card px-4 py-2 text-xs text-foreground hover:bg-secondary active:scale-95 transition-all">
              <FileText size={13} /> Download script (.txt)
            </button>
            <button onClick={() => downloadLatest("voice")} className="flex items-center gap-2 rounded-lg border border-border bg-card px-4 py-2 text-xs text-foreground hover:bg-secondary active:scale-95 transition-all">
              <Music size={13} /> Download voiceover (.mp3)
            </button>
          </div>
        </div>

        {/* Aspect ratio export */}
        <div className={`${cardClass} border-t-2 border-t-primary/50 mb-6`}>
          <div className="flex items-center gap-3 mb-4">
            <div className="rounded-lg bg-primary/10 p-2 text-primary"><Crop size={16} /></div>
            <h2 className="text-base font-semibold">Cross-posting format</h2>
          </div>
          <div className="flex gap-2 mb-4">
            {Object.entries(ASPECT_LABELS).map(([ratio, label]) => (
              <button
                key={ratio}
                onClick={() => setAspectRatio(ratio)}
                className={`flex-1 rounded-lg px-3 py-2 text-xs font-medium transition-colors
                  ${aspectRatio === ratio ? "bg-primary text-primary-foreground" : "bg-secondary text-foreground hover:bg-secondary/80"}`}
              >
                {label}
              </button>
            ))}
          </div>
          <button
            onClick={handleExportVariant}
            disabled={exporting || exportStatus?.status === "PENDING" || exportStatus?.status === "STARTED"}
            className="w-full flex items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all disabled:opacity-50"
          >
            {exporting || exportStatus?.status === "PENDING" || exportStatus?.status === "STARTED"
              ? <><Loader2 size={14} className="animate-spin" /> Re-encoding…</>
              : <><Crop size={14} /> Export {aspectRatio}</>}
          </button>
          {exportStatus?.status === "SUCCESS" && (
            <button onClick={handleDownloadExport} className="mt-3 w-full flex items-center justify-center gap-2 rounded-lg border border-border bg-card px-4 py-2 text-xs text-foreground hover:bg-secondary active:scale-95 transition-all">
              <Download size={13} /> Download {aspectRatio} version
            </button>
          )}
          {exportStatus?.status === "FAILURE" && (
            <p className="mt-3 text-xs text-red-400">{exportStatus.error}</p>
          )}
        </div>

        {/* Thumbnail */}
        <div className={`${cardClass} border-t-2 border-t-primary/50`}>
          <div className="flex items-center gap-3 mb-4">
            <div className="rounded-lg bg-primary/10 p-2 text-primary"><ImageIcon size={16} /></div>
            <h2 className="text-base font-semibold">Thumbnail</h2>
          </div>
          <input
            className={inputClass}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Describe the thumbnail — e.g. 'bold text: 3 STUDY TIPS, laptop and coffee on a desk'"
          />
          <button
            onClick={handleGenerateThumbnail}
            disabled={thumbLoading}
            className="mt-3 w-full flex items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all disabled:opacity-50"
          >
            {thumbLoading ? <><Loader2 size={14} className="animate-spin" /> Generating…</> : <><Sparkles size={14} /> Generate Thumbnail</>}
          </button>
          {thumbError && <p className="mt-3 text-xs text-red-400">{thumbError}</p>}
          {thumbUrl && (
            <img src={thumbUrl} alt="Generated thumbnail" className="mt-4 rounded-lg border border-border w-full max-w-xs" />
          )}
        </div>

        {exportError && (
          <div className="mt-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">{exportError}</div>
        )}
      </div>
    </DashboardLayout>
  );
};

export default Export;
