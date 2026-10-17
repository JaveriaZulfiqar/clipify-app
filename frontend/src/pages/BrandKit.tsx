import { useEffect, useState } from "react";
import { Palette, Image as ImageIcon, Film, Trash2, Loader2, Plus } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState } from "@/components/EmptyState";
import { Skeleton } from "@/components/ui/skeleton";
import { apiFetch, apiFetchForm } from "@/lib/apiClient";

interface BrandKitItem {
  id: string;
  name: string;
  watermark_url: string | null;
  watermark_position: string;
  intro_url: string | null;
  outro_url: string | null;
}

const cardClass = "rounded-xl border border-border bg-card p-6";
const labelClass = "text-sm font-medium text-foreground mb-2 block";
const inputClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary";

const POSITIONS = ["bottom-right", "bottom-left", "top-right", "top-left"] as const;

const BrandKit = () => {
  const [kits, setKits] = useState<BrandKitItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const [name, setName] = useState("");
  const [position, setPosition] = useState<typeof POSITIONS[number]>("bottom-right");
  const [watermarkFile, setWatermarkFile] = useState<File | null>(null);
  const [introFile, setIntroFile] = useState<File | null>(null);
  const [outroFile, setOutroFile] = useState<File | null>(null);

  const load = () => {
    setLoading(true);
    apiFetch<BrandKitItem[]>("/brand-kits")
      .then(setKits)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Could not load brand kits"))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);

  const handleCreate = async () => {
    if (!name.trim()) { setError("Give this brand kit a name."); return; }
    if (!watermarkFile && !introFile && !outroFile) {
      setError("Add at least a watermark, intro, or outro — an empty brand kit does nothing.");
      return;
    }
    setError("");
    setCreating(true);
    try {
      const form = new FormData();
      form.append("name", name.trim());
      form.append("watermark_position", position);
      if (watermarkFile) form.append("watermark", watermarkFile);
      if (introFile) form.append("intro", introFile);
      if (outroFile) form.append("outro", outroFile);
      const kit = await apiFetchForm<BrandKitItem>("/brand-kits", form);
      setKits((prev) => [kit, ...prev]);
      setName("");
      setWatermarkFile(null);
      setIntroFile(null);
      setOutroFile(null);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not create brand kit");
    } finally {
      setCreating(false);
    }
  };

  const handleDelete = async (id: string) => {
    setDeleting(id);
    try {
      await apiFetch(`/brand-kits/${id}`, { method: "DELETE" });
      setKits((prev) => prev.filter((k) => k.id !== id));
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not delete brand kit");
    } finally {
      setDeleting(null);
    }
  };

  return (
    <DashboardLayout>
      <div className="flex h-full flex-col">
        <PageHeader
          icon={Palette}
          title="Brand Kit"
          subtitle="Save a watermark, intro, and outro once — attach them to a project at creation instead of re-uploading every time"
        />

        <div className="flex-1 overflow-y-auto px-6 py-5 animate-in fade-in slide-in-from-bottom-1 duration-300">
          {error && (
            <div className="mb-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">{error}</div>
          )}

          <div className={`${cardClass} border-t-2 border-t-primary/50 mb-6`}>
            <div className="flex items-center gap-3 mb-4">
              <div className="rounded-lg bg-primary/10 p-2 text-primary"><Plus size={16} /></div>
              <h2 className="text-sm font-semibold">New Brand Kit</h2>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="sm:col-span-2">
                <label className={labelClass}>Name</label>
                <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Main channel branding" />
              </div>
              <div>
                <label className={labelClass}>Watermark image <span className="text-muted-foreground font-normal">(optional)</span></label>
                <input type="file" accept="image/*" className={inputClass} onChange={(e) => setWatermarkFile(e.target.files?.[0] ?? null)} />
              </div>
              <div>
                <label className={labelClass}>Watermark position</label>
                <div className="flex flex-wrap gap-2">
                  {POSITIONS.map((p) => (
                    <button
                      key={p}
                      type="button"
                      onClick={() => setPosition(p)}
                      className={`rounded-lg px-3 py-2 text-xs font-medium transition-colors
                        ${position === p ? "bg-primary text-primary-foreground" : "bg-secondary text-foreground hover:bg-secondary/80"}`}
                    >
                      {p}
                    </button>
                  ))}
                </div>
              </div>
              <div>
                <label className={labelClass}>Intro clip <span className="text-muted-foreground font-normal">(optional)</span></label>
                <input type="file" accept="video/*" className={inputClass} onChange={(e) => setIntroFile(e.target.files?.[0] ?? null)} />
              </div>
              <div>
                <label className={labelClass}>Outro clip <span className="text-muted-foreground font-normal">(optional)</span></label>
                <input type="file" accept="video/*" className={inputClass} onChange={(e) => setOutroFile(e.target.files?.[0] ?? null)} />
              </div>
            </div>
            <p className="mt-3 text-xs text-muted-foreground">
              Intro/outro clips work best with their own audio track (even silence) — a soundless clip may fail to splice in and gets skipped automatically.
            </p>
            <button
              onClick={handleCreate}
              disabled={creating}
              className="mt-4 flex items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all disabled:opacity-50"
            >
              {creating ? <><Loader2 size={14} className="animate-spin" /> Uploading…</> : <><Plus size={14} /> Save Brand Kit</>}
            </button>
          </div>

          {loading ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {[0, 1, 2].map((i) => <Skeleton key={i} className="h-40 w-full rounded-xl" />)}
            </div>
          ) : kits.length === 0 ? (
            <EmptyState icon={Palette} title="No brand kits yet" description="Create one above to reuse your watermark and intro/outro across every project." />
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {kits.map((k) => (
                <div key={k.id} className={`${cardClass} flex flex-col gap-3`}>
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="text-sm font-semibold truncate">{k.name}</h3>
                    <button
                      onClick={() => handleDelete(k.id)}
                      disabled={deleting === k.id}
                      className="text-muted-foreground hover:text-red-400 transition-colors shrink-0"
                      title="Delete brand kit"
                    >
                      {deleting === k.id ? <Loader2 size={14} className="animate-spin" /> : <Trash2 size={14} />}
                    </button>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {k.watermark_url && (
                      <span className="inline-flex items-center gap-1 rounded-md bg-secondary px-2 py-0.5 text-xs text-muted-foreground">
                        <ImageIcon size={10} /> Watermark · {k.watermark_position}
                      </span>
                    )}
                    {k.intro_url && (
                      <span className="inline-flex items-center gap-1 rounded-md bg-secondary px-2 py-0.5 text-xs text-muted-foreground">
                        <Film size={10} /> Intro
                      </span>
                    )}
                    {k.outro_url && (
                      <span className="inline-flex items-center gap-1 rounded-md bg-secondary px-2 py-0.5 text-xs text-muted-foreground">
                        <Film size={10} /> Outro
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </DashboardLayout>
  );
};

export default BrandKit;
