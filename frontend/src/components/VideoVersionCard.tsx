import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Download, Film, Loader2, Play, RefreshCw, Scissors, Send } from "lucide-react";
import { apiFetchBlob } from "@/lib/apiClient";
import { openForReuse } from "@/lib/reuse";

/** File name for a download: the project title plus the version, with the real extension (a download once came out as
 * "assembly-v1" with no extension, so the Mac did not know it was a video). */
export function downloadName(title: string, label: string, storageUrl: string): string {
  const ext = (storageUrl.split("?")[0].match(/\.([a-z0-9]{2,4})$/i)?.[1] ?? "bin").toLowerCase();
  const slug = title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60) || "clipify";
  return `${slug}-${label}.${ext}`;
}

export async function saveArtifact(projectId: string, artifactId: string, filename: string): Promise<void> {
  const blob = await apiFetchBlob(`/projects/${projectId}/versions/${artifactId}/download`);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

interface Props {
  projectId: string;
  projectTitle: string;
  artifactId: string;
  versionNumber: number;
  storageUrl: string;
  createdAt: string;
  latest: boolean;
  platform?: string | null;
  note?: string | null;
}

/** One rendered video: watch it here, and (for the newest version) change its scenes, make a new version, or publish it. */
export function VideoVersionCard({ projectId, projectTitle, artifactId, versionNumber, storageUrl, createdAt, latest, platform, note }: Props) {
  const navigate = useNavigate();
  const [src, setSrc] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState("");
  const urlRef = useRef<string | null>(null);

  useEffect(() => () => { if (urlRef.current) URL.revokeObjectURL(urlRef.current); }, []);

  const watch = async () => {
    setLoading(true); setError("");
    try {
      const blob = await apiFetchBlob(`/projects/${projectId}/versions/${artifactId}/download`);
      urlRef.current = URL.createObjectURL(blob);
      setSrc(urlRef.current);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not load the video");
    } finally {
      setLoading(false);
    }
  };

  const go = async (key: string, to: string) => {
    setBusy(key); setError("");
    try {
      await openForReuse(projectId, platform ?? undefined);
      navigate(to);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not open this video");
      setBusy(null);
    }
  };

  const download = async () => {
    setBusy("download"); setError("");
    try {
      await saveArtifact(projectId, artifactId, downloadName(projectTitle, `video-v${versionNumber}`, storageUrl));
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Download failed");
    } finally {
      setBusy(null);
    }
  };

  const btn = "inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold transition-colors disabled:opacity-50";
  return (
    <div className="flex flex-col gap-4 rounded-2xl border border-border bg-card p-4 sm:flex-row">
      <div className="relative mx-auto aspect-[9/16] w-44 shrink-0 overflow-hidden rounded-xl bg-gradient-to-b from-primary/90 to-accent-2/80 sm:mx-0">
        {src ? (
          <video src={src} controls autoPlay playsInline className="h-full w-full bg-black object-contain" />
        ) : (
          <button type="button" onClick={watch} disabled={loading}
            className="flex h-full w-full flex-col items-center justify-center gap-2 text-white">
            <span className="flex h-14 w-14 items-center justify-center rounded-full bg-white/20 ring-2 ring-white/60 backdrop-blur transition-transform hover:scale-105">
              {loading ? <Loader2 size={24} className="animate-spin" /> : <Play size={24} className="ml-1" fill="currentColor" />}
            </span>
            <span className="text-xs font-semibold">{loading ? "Loading video…" : "Watch"}</span>
          </button>
        )}
      </div>

      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex flex-wrap items-center gap-2">
          <Film size={15} className="text-primary" />
          <p className="text-sm font-semibold">Video version {versionNumber}</p>
          {latest && <span className="rounded-md bg-accent-3/20 px-1.5 py-0.5 text-[10px] font-bold text-accent-2">Latest</span>}
        </div>
        <p className="mt-0.5 text-xs text-muted-foreground">Made {new Date(createdAt).toLocaleString()}</p>
        {note && <p className="mt-1 text-xs text-foreground/80">{note}</p>}

        {latest ? (
          <>
            <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-2">
              <button type="button" onClick={() => go("edit", "/video")} disabled={!!busy} className={`${btn} border border-border bg-background hover:border-primary/50`}
                title="Open the scene editor: swap any scene's footage, change captions or the look, then render again">
                {busy === "edit" ? <Loader2 size={13} className="animate-spin" /> : <Scissors size={13} />} Edit scenes
              </button>
              <button type="button" onClick={() => go("regen", "/video")} disabled={!!busy} className={`${btn} border border-border bg-background hover:border-primary/50`}
                title="Render the video again with new footage; this version stays here">
                {busy === "regen" ? <Loader2 size={13} className="animate-spin" /> : <RefreshCw size={13} />} Make a new version
              </button>
              <button type="button" onClick={() => go("publish", "/publish")} disabled={!!busy} className={`${btn} bg-primary text-primary-foreground hover:brightness-110`}>
                {busy === "publish" ? <Loader2 size={13} className="animate-spin" /> : <Send size={13} />} Publish or repost
              </button>
              <button type="button" onClick={download} disabled={!!busy} className={`${btn} border border-border bg-background hover:border-primary/50`}>
                {busy === "download" ? <Loader2 size={13} className="animate-spin" /> : <Download size={13} />} Download MP4
              </button>
            </div>
            <p className="mt-2 text-[11px] text-muted-foreground">Edits are saved as a new version; this one stays in the history.</p>
          </>
        ) : (
          <div className="mt-4 flex flex-wrap gap-2">
            <button type="button" onClick={download} disabled={!!busy} className={`${btn} border border-border bg-background hover:border-primary/50`}>
              {busy === "download" ? <Loader2 size={13} className="animate-spin" /> : <Download size={13} />} Download MP4
            </button>
            <p className="basis-full text-[11px] text-muted-foreground">An earlier version, kept for reference. Editing and publishing start from the latest one.</p>
          </div>
        )}
        {error && <p className="mt-2 text-xs text-red-500">{error}</p>}
      </div>
    </div>
  );
}
