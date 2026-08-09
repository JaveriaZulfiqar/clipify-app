import { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { ArrowLeft, FileText, Mic, Video, Download, Loader2 } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { apiFetch, apiFetchBlob } from "@/lib/apiClient";

interface Artifact {
  id: string;
  stage: string;
  type: "script" | "voice" | "video";
  version_number: number;
  storage_url: string;
  created_at: string;
}

interface ProjectDetail {
  id: string;
  title: string;
  platform: string;
}

const typeIcon: Record<Artifact["type"], typeof FileText> = {
  script: FileText,
  voice: Mic,
  video: Video,
};

const cardClass = "rounded-xl border border-border bg-card p-4";

const ProjectVersions = () => {
  const { projectId } = useParams<{ projectId: string }>();
  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [downloading, setDownloading] = useState<string | null>(null);

  useEffect(() => {
    if (!projectId) return;
    Promise.all([
      apiFetch<ProjectDetail>(`/projects/${projectId}`),
      apiFetch<Artifact[]>(`/projects/${projectId}/versions`),
    ])
      .then(([p, v]) => { setProject(p); setArtifacts(v); })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Could not load version history"))
      .finally(() => setLoading(false));
  }, [projectId]);

  const download = async (artifact: Artifact) => {
    setDownloading(artifact.id);
    try {
      const blob = await apiFetchBlob(`/projects/${projectId}/versions/${artifact.id}/download`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${artifact.stage}-v${artifact.version_number}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Download failed");
    } finally {
      setDownloading(null);
    }
  };

  const grouped = artifacts.reduce<Record<string, Artifact[]>>((acc, a) => {
    (acc[a.stage] ??= []).push(a);
    return acc;
  }, {});

  return (
    <DashboardLayout>
      <div className="mx-auto max-w-4xl px-6 py-8">
        <Link to="/projects" className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-primary transition-colors mb-4">
          <ArrowLeft size={12} /> Back to Projects
        </Link>

        <div className="mb-8">
          <h1 className="text-3xl font-bold bg-gradient-to-r from-primary to-emerald-300 bg-clip-text text-transparent">
            {project?.title ?? "Version History"}
          </h1>
          <p className="text-sm text-muted-foreground mt-1">Every generated script, voiceover, and video version for this project.</p>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">{error}</div>
        )}

        {loading ? (
          <p className="text-sm text-muted-foreground text-center py-12">Loading…</p>
        ) : artifacts.length === 0 ? (
          <div className="rounded-xl border border-dashed border-border p-12 text-center text-sm text-muted-foreground">
            No versions yet — generate a script or voiceover from this project to see history here.
          </div>
        ) : (
          <div className="flex flex-col gap-6">
            {Object.entries(grouped).map(([stage, items]) => (
              <div key={stage}>
                <h2 className="text-sm font-semibold text-muted-foreground uppercase tracking-wide mb-3">{stage}</h2>
                <div className="flex flex-col gap-2">
                  {items.map((a) => {
                    const Icon = typeIcon[a.type];
                    return (
                      <div key={a.id} className={`${cardClass} flex items-center gap-4`}>
                        <div className="rounded-lg bg-primary/10 p-2 text-primary shrink-0"><Icon size={16} /></div>
                        <div className="flex-1 min-w-0">
                          <p className="text-sm font-medium">Version {a.version_number}</p>
                          <p className="text-xs text-muted-foreground">{new Date(a.created_at).toLocaleString()}</p>
                        </div>
                        <button
                          onClick={() => download(a)}
                          disabled={downloading === a.id}
                          className="flex items-center gap-1.5 rounded-lg border border-border bg-secondary px-3 py-1.5 text-xs font-medium text-foreground hover:bg-secondary/80 transition-colors disabled:opacity-50"
                        >
                          {downloading === a.id ? <Loader2 size={12} className="animate-spin" /> : <Download size={12} />} Download
                        </button>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </DashboardLayout>
  );
};

export default ProjectVersions;
