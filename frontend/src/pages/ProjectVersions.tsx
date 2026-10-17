import { useEffect, useRef, useState } from "react";
import { useParams, useNavigate, useLocation } from "react-router-dom";
import { ArrowLeft, FileText, Mic, Video, Image as ImageIcon, Download, Loader2, Eye, EyeOff, Youtube, Facebook } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { apiFetch, apiFetchBlob } from "@/lib/apiClient";

interface Artifact {
  id: string;
  stage: string;
  type: "script" | "voice" | "video" | "thumbnail";
  version_number: number;
  storage_url: string;
  platform: string | null;
  created_at: string;
  note: string | null;
}

interface PublishItem {
  publish_job_id: string;
  status: string;
  platform: string;
  external_url: string | null;
  error_message: string | null;
  title: string | null;
  published_at: string | null;
  scheduled_at: string | null;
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
  thumbnail: ImageIcon,
};

const platformIcon: Record<string, typeof Youtube> = { youtube: Youtube, facebook: Facebook };
const platformLabel: Record<string, string> = { youtube: "YouTube", facebook: "Facebook" };

const cardClass = "rounded-xl border border-border bg-card p-4";

// Artifact types that render as a media blob URL; "script" is fetched as
// text instead since there's nothing useful to preview a text blob as.
const MEDIA_TYPES = new Set<Artifact["type"]>(["voice", "video", "thumbnail"]);

const ProjectVersions = () => {
  const { projectId } = useParams<{ projectId: string }>();
  const navigate = useNavigate();
  const location = useLocation();
  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [publishes, setPublishes] = useState<PublishItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [downloading, setDownloading] = useState<string | null>(null);
  const [previewLoading, setPreviewLoading] = useState<string | null>(null);
  const [open, setOpen] = useState<Set<string>>(new Set());
  const mediaUrls = useRef<Record<string, string>>({});
  const scriptText = useRef<Record<string, string>>({});
  const [, forceRender] = useState(0);

  useEffect(() => {
    if (!projectId) return;
    Promise.all([
      apiFetch<ProjectDetail>(`/projects/${projectId}`),
      apiFetch<Artifact[]>(`/projects/${projectId}/versions`),
    ])
      .then(([p, v]) => { setProject(p); setArtifacts(v); })
      .then(() => apiFetch<PublishItem[]>(`/publish/project/${projectId}`).then(setPublishes).catch(() => { /* none yet */ }))
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Could not load version history"))
      .finally(() => setLoading(false));
  }, [projectId]);

  // Object URLs are only good for the life of this page — revoke them on
  // unmount so navigating between projects doesn't leak blob memory.
  useEffect(() => {
    return () => { Object.values(mediaUrls.current).forEach((u) => URL.revokeObjectURL(u)); };
  }, []);

  const togglePreview = async (artifact: Artifact) => {
    if (open.has(artifact.id)) {
      setOpen((prev) => { const next = new Set(prev); next.delete(artifact.id); return next; });
      return;
    }
    const alreadyLoaded = MEDIA_TYPES.has(artifact.type) ? mediaUrls.current[artifact.id] : scriptText.current[artifact.id];
    if (!alreadyLoaded) {
      setPreviewLoading(artifact.id);
      try {
        const blob = await apiFetchBlob(`/projects/${projectId}/versions/${artifact.id}/download`);
        if (artifact.type === "script") {
          scriptText.current[artifact.id] = await blob.text();
        } else {
          mediaUrls.current[artifact.id] = URL.createObjectURL(blob);
        }
      } catch (e: unknown) {
        setError(e instanceof Error ? e.message : "Could not load preview");
        setPreviewLoading(null);
        return;
      }
      setPreviewLoading(null);
      forceRender((n) => n + 1);
    }
    setOpen((prev) => new Set(prev).add(artifact.id));
  };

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
        <button
          type="button"
          onClick={() => (location.key === "default" ? navigate("/projects") : navigate(-1))}
          className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-primary transition-colors mb-4"
        >
          <ArrowLeft size={12} /> Back
        </button>

        <div className="mb-8">
          <h1 className="text-3xl font-bold bg-gradient-to-r from-primary to-emerald-300 bg-clip-text text-transparent">
            {project?.title ?? "Version History"}
          </h1>
          <p className="text-sm text-muted-foreground mt-1">Every generated script, voiceover, thumbnail, and video version for this project — open one to preview it right here.</p>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">{error}</div>
        )}

        {publishes.length > 0 && (
          <div className="mb-6">
            <h2 className="text-sm font-semibold text-muted-foreground uppercase tracking-wide mb-3">Published</h2>
            <div className="flex flex-col gap-2">
              {publishes.map((p) => {
                const PIcon = platformIcon[p.platform];
                return (
                  <div key={p.publish_job_id} className={`${cardClass} flex items-center gap-3`}>
                    <div className="rounded-lg bg-primary/10 p-2 text-primary shrink-0">{PIcon ? <PIcon size={16} /> : null}</div>
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-medium truncate">{p.title || platformLabel[p.platform] || p.platform}</p>
                      <p className="text-xs text-muted-foreground">
                        {platformLabel[p.platform] ?? p.platform} · {p.status}
                        {p.published_at ? ` · ${new Date(p.published_at).toLocaleString()}` : p.scheduled_at ? ` · scheduled ${new Date(p.scheduled_at).toLocaleString()}` : ""}
                      </p>
                      {p.error_message && <p className="text-xs text-red-400 mt-0.5">{p.error_message}</p>}
                    </div>
                    {p.external_url && (
                      <a href={p.external_url} target="_blank" rel="noreferrer" className="text-xs font-medium text-primary hover:underline shrink-0">Open</a>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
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
                    const PlatformIcon = a.platform ? platformIcon[a.platform] : null;
                    const isOpen = open.has(a.id);
                    const isPreviewLoading = previewLoading === a.id;
                    const mediaUrl = mediaUrls.current[a.id];
                    const text = scriptText.current[a.id];
                    return (
                      <div key={a.id} className={cardClass}>
                        <div className="flex items-center gap-4">
                          <div className="rounded-lg bg-primary/10 p-2 text-primary shrink-0"><Icon size={16} /></div>
                          <div className="flex-1 min-w-0">
                            <div className="flex items-center gap-2">
                              <p className="text-sm font-medium">Version {a.version_number}</p>
                              {a.type === "video" && a.version_number === Math.max(...items.filter((x) => x.type === "video").map((x) => x.version_number)) && (
                                <span className="rounded-md bg-primary/10 px-1.5 py-0.5 text-[10px] font-semibold text-primary">Latest</span>
                              )}
                              {project?.platform === "both" && PlatformIcon && (
                                <span className="inline-flex items-center gap-1 rounded-md bg-secondary px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">
                                  <PlatformIcon size={9} /> {platformLabel[a.platform ?? ""]}
                                </span>
                              )}
                            </div>
                            {a.note && <p className="text-xs text-foreground/80 mt-0.5">{a.note}</p>}
                            <p className="text-xs text-muted-foreground">{new Date(a.created_at).toLocaleString()}</p>
                          </div>
                          <button
                            onClick={() => togglePreview(a)}
                            disabled={isPreviewLoading}
                            className="flex items-center gap-1.5 rounded-lg border border-border bg-secondary px-3 py-1.5 text-xs font-medium text-foreground hover:bg-secondary/80 transition-colors disabled:opacity-50"
                          >
                            {isPreviewLoading ? <Loader2 size={12} className="animate-spin" /> : isOpen ? <EyeOff size={12} /> : <Eye size={12} />}
                            {isOpen ? "Hide" : "Preview"}
                          </button>
                          <button
                            onClick={() => download(a)}
                            disabled={downloading === a.id}
                            className="flex items-center gap-1.5 rounded-lg border border-border bg-secondary px-3 py-1.5 text-xs font-medium text-foreground hover:bg-secondary/80 transition-colors disabled:opacity-50"
                          >
                            {downloading === a.id ? <Loader2 size={12} className="animate-spin" /> : <Download size={12} />} Download
                          </button>
                        </div>

                        {isOpen && (
                          <div className="mt-3 pl-[3.25rem]">
                            {a.type === "video" && mediaUrl && (
                              <video controls src={mediaUrl} className="w-full max-h-96 rounded-lg bg-black" />
                            )}
                            {a.type === "voice" && mediaUrl && (
                              <audio controls src={mediaUrl} className="w-full" />
                            )}
                            {a.type === "thumbnail" && mediaUrl && (
                              <img src={mediaUrl} alt="Thumbnail preview" className="max-h-96 rounded-lg object-contain" />
                            )}
                            {a.type === "script" && text && (
                              <pre className="whitespace-pre-wrap font-sans text-xs leading-relaxed bg-background/60 border border-border rounded-lg p-3 max-h-72 overflow-y-auto">{text}</pre>
                            )}
                          </div>
                        )}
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
