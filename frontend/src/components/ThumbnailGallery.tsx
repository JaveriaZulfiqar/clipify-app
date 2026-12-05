import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CheckCircle2, Download, Image as ImageIcon, Loader2, Pencil, Star } from "lucide-react";
import { apiFetch, apiFetchBlob } from "@/lib/apiClient";
import { downloadName, saveArtifact } from "@/components/VideoVersionCard";

export interface ThumbItem {
  artifact_id: string;
  created_at: string | null;
  label: string;
  prompt: string | null;
  chosen: boolean;
  chosen_for: string[];
  picked_before: boolean;
  editable: boolean;
  platform: string | null;
  project_id?: string;
  project_title?: string;
}

/** One thumbnail picture, fetched through the API (storage links are not reachable from the browser). */
export function ThumbPicture({ projectId, artifactId, className = "" }: { projectId: string; artifactId: string; className?: string }) {
  const [url, setUrl] = useState("");
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let alive = true;
    let made = "";
    apiFetchBlob(`/projects/${projectId}/versions/${artifactId}/download`)
      .then((b) => { made = URL.createObjectURL(b); if (alive) setUrl(made); })
      .catch(() => alive && setFailed(true));
    return () => { alive = false; if (made) URL.revokeObjectURL(made); };
  }, [projectId, artifactId]);
  if (url) return <img src={url} alt="Thumbnail" className={`object-cover ${className}`} loading="lazy" />;
  return (
    <div className={`flex items-center justify-center bg-secondary text-muted-foreground ${failed ? "" : "animate-pulse"} ${className}`}>
      {failed && <ImageIcon size={18} />}
    </div>
  );
}

const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "");

/** A thumbnail card with what can be done with it: use it for the video, edit it in the Studio, download it. */
export function ThumbCard({ item, projectId, projectTitle, showProject = false, onUse }: {
  item: ThumbItem; projectId: string; projectTitle: string; showProject?: boolean; onUse?: (t: ThumbItem) => Promise<void>;
}) {
  const navigate = useNavigate();
  const [busy, setBusy] = useState<"" | "use" | "download">("");
  const [error, setError] = useState("");
  const act = async (kind: "use" | "download", fn: () => Promise<void>) => {
    setBusy(kind); setError("");
    try { await fn(); } catch (e: unknown) { setError(e instanceof Error ? e.message : "That did not work"); } finally { setBusy(""); }
  };
  const btn = "flex flex-1 items-center justify-center gap-1 rounded-md px-2 py-1.5 text-[11px] font-semibold transition-colors disabled:opacity-50";
  return (
    <div className={`flex flex-col overflow-hidden rounded-xl bg-card transition-all ${item.chosen ? "border-[3px] border-primary shadow-lg ring-4 ring-primary/25" : "border-2 border-border hover:border-primary/50"}`}>
      <div className="relative">
        <ThumbPicture projectId={projectId} artifactId={item.artifact_id} className="aspect-video w-full" />
        {item.chosen && (
          <span className="absolute left-1.5 top-1.5 flex items-center gap-1 rounded-md bg-primary px-1.5 py-0.5 text-[10px] font-bold text-primary-foreground">
            <CheckCircle2 size={11} /> Goes out with the video{item.chosen_for.length === 1 && item.platform == null ? "" : item.chosen_for.length === 1 ? ` (${item.chosen_for[0] === "youtube" ? "YouTube" : "Facebook"})` : ""}
          </span>
        )}
        {!item.chosen && item.picked_before && (
          <span className="absolute left-1.5 top-1.5 flex items-center gap-1 rounded-md bg-black/65 px-1.5 py-0.5 text-[10px] font-semibold text-white"><Star size={10} /> Picked before</span>
        )}
      </div>
      <div className="flex flex-1 flex-col gap-1.5 p-2.5">
        {showProject && <p className="line-clamp-1 text-xs font-semibold text-foreground" title={projectTitle}>{projectTitle}</p>}
        <p className="text-[11px] text-muted-foreground">{item.label} · {when(item.created_at)}</p>
        <div className="mt-auto flex gap-1.5">
          {onUse && !item.chosen && (
            <button type="button" className={`${btn} bg-primary text-primary-foreground hover:brightness-110`} disabled={!!busy} onClick={() => act("use", () => onUse(item))}>
              {busy === "use" ? <Loader2 size={11} className="animate-spin" /> : <CheckCircle2 size={11} />} Use this
            </button>
          )}
          <button type="button" className={`${btn} border-2 border-primary/40 text-primary hover:bg-primary/10`} disabled={!!busy}
            onClick={() => navigate(`/studio?project=${projectId}&thumb=${item.artifact_id}`)} title={item.editable ? "Opens with all its layers" : "Opens as a picture you can edit on top of"}>
            <Pencil size={11} /> Edit
          </button>
          <button type="button" className={`${btn} border-2 border-border text-foreground hover:bg-secondary`} disabled={!!busy} title="Download"
            onClick={() => act("download", () => saveArtifact(projectId, item.artifact_id, downloadName(projectTitle, `thumbnail-${item.artifact_id.slice(0, 6)}`, "x.png")))}>
            {busy === "download" ? <Loader2 size={11} className="animate-spin" /> : <Download size={11} />}
          </button>
        </div>
        {error && <p className="text-[11px] text-red-500">{error}</p>}
      </div>
    </div>
  );
}

const PAGE = 12;

/** Every thumbnail one project has had, newest first, the chosen one highlighted. With focus (the project card's "Thumbnails"
 * link), the page jumps here once the list is in, not before, or the jump lands short. */
export function ThumbnailGallery({ projectId, projectTitle, focus = false }: { projectId: string; projectTitle: string; focus?: boolean }) {
  const [items, setItems] = useState<ThumbItem[] | null>(null);
  const [error, setError] = useState("");
  const [shown, setShown] = useState(PAGE);
  const [onlyPicked, setOnlyPicked] = useState(false);

  const load = useCallback(() => {
    apiFetch<{ thumbnails: ThumbItem[] }>(`/projects/${projectId}/thumbnails`)
      .then((r) => setItems(r.thumbnails))
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Could not load the thumbnails"));
  }, [projectId]);
  useEffect(load, [load]);
  const root = useRef<HTMLDivElement>(null);
  const jumped = useRef(false);
  useEffect(() => {
    if (!focus || !items || jumped.current) return;
    jumped.current = true;
    requestAnimationFrame(() => root.current?.parentElement?.scrollIntoView({ block: "start" }));
  }, [focus, items]);

  const use = async (t: ThumbItem) => {
    await apiFetch("/export/thumbnail/select", { method: "POST", body: JSON.stringify({ project_id: projectId, artifact_id: t.artifact_id, manual: true }) });
    load();
  };

  if (error) return <p className="text-sm text-red-500">{error}</p>;
  if (!items) return <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 size={14} className="animate-spin" /> Loading thumbnails…</p>;
  if (!items.length) return <p className="rounded-xl border border-dashed border-border p-6 text-center text-sm text-muted-foreground">No thumbnails yet. Make one on the Export page or in the Thumbnail Studio.</p>;

  const list = onlyPicked ? items.filter((t) => t.chosen || t.picked_before) : items;
  return (
    <div ref={root}>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <button type="button" onClick={() => setOnlyPicked(false)} className={`rounded-full px-3 py-1 text-xs font-semibold ${!onlyPicked ? "opt opt-on" : "opt"}`}>All ({items.length})</button>
        <button type="button" onClick={() => setOnlyPicked(true)} className={`rounded-full px-3 py-1 text-xs font-semibold ${onlyPicked ? "opt opt-on" : "opt"}`}>
          Picked ({items.filter((t) => t.chosen || t.picked_before).length})
        </button>
        <span className="text-[11px] text-muted-foreground">“Use this” makes it the thumbnail that goes out with the video.</span>
      </div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {list.slice(0, shown).map((t) => <ThumbCard key={t.artifact_id} item={t} projectId={projectId} projectTitle={projectTitle} onUse={use} />)}
      </div>
      {list.length > shown && (
        <button type="button" onClick={() => setShown((n) => n + PAGE)} className="mt-3 w-full rounded-lg border-2 border-primary/30 py-2 text-xs font-semibold text-primary hover:bg-primary/5">
          Show more ({list.length - shown} left)
        </button>
      )}
    </div>
  );
}
