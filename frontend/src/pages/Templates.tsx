import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { LayoutTemplate, Sparkles, Mic, Film, Music, Trash2, Loader2, ArrowRight, Star } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { apiFetch } from "@/lib/apiClient";
import { ensureProjectId, updateCurrentProject } from "@/lib/projectStore";

interface Template {
  id: string;
  name: string;
  description: string | null;
  platform: string;
  style: string;
  tone: string;
  duration: string;
  voice_gender: string;
  voice_pitch: string;
  voice_speed: string;
  bg_music: boolean;
  music_style: string | null;
  brightness: number;
  contrast: number;
  saturation: number;
  zoom: boolean;
  is_builtin: boolean;
}

const cardClass = "rounded-xl border border-border bg-card p-6";

const styleLabel: Record<string, string> = {
  storytelling: "Storytelling", listicle: "Listicle", news: "News",
  "cash-cow": "Cash-Cow", educational: "Educational", motivational: "Motivational",
};

const Templates = () => {
  const navigate = useNavigate();
  const [templates, setTemplates] = useState<Template[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [applying, setApplying] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    apiFetch<Template[]>("/templates")
      .then(setTemplates)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Could not load templates"))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);

  const useTemplate = async (t: Template) => {
    setError("");
    setApplying(t.id);
    try {
      await ensureProjectId(t.name, t.platform === "youtube" ? "YouTube Shorts" : "Facebook Reels");
      updateCurrentProject({
        platform: t.platform === "youtube" ? "YouTube Shorts" : "Facebook Reels",
        style: t.style,
        tone: t.tone,
        duration: t.duration,
        voiceGender: t.voice_gender,
        voicePitch: t.voice_pitch,
        voiceSpeed: t.voice_speed,
        bgMusic: t.bg_music,
        musicStyle: t.music_style ?? undefined,
        brightness: t.brightness,
        contrast: t.contrast,
        saturation: t.saturation,
        zoom: t.zoom,
      });
      navigate("/input");
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not start from this template");
    } finally {
      setApplying(null);
    }
  };

  const deleteTemplate = async (id: string) => {
    setDeleting(id);
    try {
      await apiFetch(`/templates/${id}`, { method: "DELETE" });
      setTemplates((prev) => prev.filter((t) => t.id !== id));
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not delete template");
    } finally {
      setDeleting(null);
    }
  };

  return (
    <DashboardLayout>
      <div className="mx-auto max-w-7xl px-6 py-8">
        <div className="relative overflow-hidden mb-8">
          <div className="absolute -top-4 -left-4 w-24 h-24 bg-primary/20 rounded-full blur-2xl" />
          <h1 className="relative text-3xl font-bold bg-gradient-to-r from-primary to-emerald-300 bg-clip-text text-transparent">
            Templates
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            Start a new project with script style, voice, and visual settings already dialed in.
          </p>
        </div>

        {error && (
          <div className="mb-6 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">{error}</div>
        )}

        {loading ? (
          <p className="text-sm text-muted-foreground text-center py-12">Loading templates…</p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {templates.map((t) => (
              <div key={t.id} className={`${cardClass} border-t-2 border-t-primary/50 flex flex-col gap-4`}>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <div className="rounded-lg bg-primary/10 p-2 text-primary shrink-0"><LayoutTemplate size={16} /></div>
                    <h2 className="text-sm font-semibold truncate">{t.name}</h2>
                  </div>
                  {t.is_builtin ? (
                    <span className="inline-flex items-center gap-1 rounded-full bg-primary/10 text-primary text-xs px-2 py-0.5 shrink-0">
                      <Star size={10} /> Built-in
                    </span>
                  ) : (
                    <button
                      onClick={() => deleteTemplate(t.id)}
                      disabled={deleting === t.id}
                      className="text-muted-foreground hover:text-red-400 transition-colors shrink-0"
                      title="Delete template"
                    >
                      {deleting === t.id ? <Loader2 size={14} className="animate-spin" /> : <Trash2 size={14} />}
                    </button>
                  )}
                </div>

                {t.description && <p className="text-xs text-muted-foreground leading-relaxed">{t.description}</p>}

                <div className="flex flex-wrap gap-1.5">
                  <span className="inline-flex items-center gap-1 rounded-md bg-secondary px-2 py-0.5 text-xs text-muted-foreground">
                    <Sparkles size={10} /> {styleLabel[t.style] ?? t.style} · {t.tone}
                  </span>
                  <span className="inline-flex items-center gap-1 rounded-md bg-secondary px-2 py-0.5 text-xs text-muted-foreground">
                    <Mic size={10} /> {t.voice_gender} · {t.voice_speed}x
                  </span>
                  <span className="inline-flex items-center gap-1 rounded-md bg-secondary px-2 py-0.5 text-xs text-muted-foreground">
                    <Film size={10} /> {t.duration}s · {t.platform === "youtube" ? "YT Shorts" : "FB Reels"}
                  </span>
                  {t.bg_music && (
                    <span className="inline-flex items-center gap-1 rounded-md bg-secondary px-2 py-0.5 text-xs text-muted-foreground">
                      <Music size={10} /> {t.music_style}
                    </span>
                  )}
                </div>

                <button
                  onClick={() => useTemplate(t)}
                  disabled={applying === t.id}
                  className="mt-auto relative overflow-hidden flex items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground shadow-md shadow-primary/30 hover:brightness-110 active:scale-95 transition-all disabled:opacity-50 before:absolute before:inset-0 before:bg-gradient-to-b before:from-white/15 before:to-transparent before:pointer-events-none"
                >
                  {applying === t.id
                    ? <><Loader2 size={13} className="animate-spin" /> Starting…</>
                    : <>Use Template <ArrowRight size={13} /></>}
                </button>
              </div>
            ))}

            {templates.length === 0 && (
              <div className="col-span-full rounded-xl border border-dashed border-border p-12 text-center text-sm text-muted-foreground">
                No templates yet.
              </div>
            )}
          </div>
        )}
      </div>
    </DashboardLayout>
  );
};

export default Templates;
