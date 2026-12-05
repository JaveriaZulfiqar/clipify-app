import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { LayoutTemplate, Sparkles, Mic, Film, Music, Trash2, Loader2, ArrowRight, Star, Flame } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState } from "@/components/EmptyState";
import { MakeFromTemplate, TemplatePreview, type TemplateFootage, type VideoTemplate } from "@/components/VideoTemplates";
import { PlatformBadge } from "@/components/PlatformBadge";
import { Skeleton } from "@/components/ui/skeleton";
import { apiFetch } from "@/lib/apiClient";
import { ensureProjectId, updateCurrentProject, startNewProject, templateExtras } from "@/lib/projectStore";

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
  use_count: number;
  popular: boolean;
  kind?: string;
  script_format?: string | null;
  caption_style?: string | null;
  caption_position?: string | null;
  caption_font?: string | null;
  transition?: string | null;
  sfx?: string | null;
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
  const [making, setMaking] = useState<VideoTemplate | null>(null);
  const [hovered, setHovered] = useState<string | null>(null);
  const [only, setOnly] = useState<"all" | "youtube" | "facebook">("all");
  const [footage, setFootage] = useState<Record<string, TemplateFootage>>({});

  const load = () => {
    setLoading(true);
    apiFetch<Template[]>("/templates")
      .then(setTemplates)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Could not load templates"))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);
  // Real clips for the ready-made template cards; without them the cards keep their colour preview.
  useEffect(() => {
    apiFetch<Record<string, TemplateFootage>>("/templates/previews").then(setFootage).catch(() => { /* colour previews */ });
  }, []);

  const applyTemplate = async (t: Template, topic = "") => {
    setError("");
    setApplying(t.id);
    try {
      // Starting from a template is always a fresh project — see Input.tsx
      // for why this reset matters (otherwise a stale projectId gets reused
      // and this silently becomes a new version of an old project instead).
      startNewProject(topic ? { topic } : {});
      apiFetch(`/templates/${t.id}/use`, { method: "POST" }).catch(() => { /* a counter, never a reason to stop */ });
      await ensureProjectId(topic || t.name, t.platform === "youtube" ? "YouTube Shorts" : "Facebook Reels");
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
        ...templateExtras(t),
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

  const videoTemplates = templates.filter((t) => t.kind === "video") as unknown as VideoTemplate[];
  const presets = templates.filter((t) => t.kind !== "video");

  return (
    <DashboardLayout>
      {making && <MakeFromTemplate t={making} footage={footage[making.id]} onClose={() => setMaking(null)} onStepByStep={(topic) => applyTemplate(making as unknown as Template, topic)} />}
      <div className="flex h-full flex-col">
        <PageHeader
          icon={LayoutTemplate}
          title="Templates"
          subtitle="Ready-made Shorts and Reels, or your own saved settings"
        />

        <div className="flex-1 overflow-y-auto px-6 py-5 animate-in fade-in slide-in-from-bottom-1 duration-300">
        {error && (
          <div className="mb-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">{error}</div>
        )}

        {!loading && videoTemplates.length > 0 && (
          <section className="mb-8">
            <div className="mb-3 flex flex-wrap items-end gap-3">
              <div>
                <h2 className="text-base font-semibold">Ready-made video templates</h2>
                <p className="text-xs text-muted-foreground">Pick one, type your topic, and Clipify writes, voices and builds the whole video. Hover a card to play it.</p>
              </div>
              <div className="ml-auto flex gap-1" role="group" aria-label="Show templates for">
                {(["all", "youtube", "facebook"] as const).map((k) => (
                  <button key={k} onClick={() => setOnly(k)}
                    className={`rounded-full px-3 py-1 text-xs font-semibold ${only === k ? "opt opt-on" : "opt"}`}>
                    {k === "all" ? "All" : k === "youtube" ? "YouTube Shorts" : "Facebook Reels"}
                  </button>
                ))}
              </div>
            </div>
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-5">
              {videoTemplates.filter((t) => only === "all" || t.platform === only).map((t) => (
                <button key={t.id} onClick={() => setMaking(t)} onMouseEnter={() => setHovered(t.id)} onMouseLeave={() => setHovered(null)}
                  onFocus={() => setHovered(t.id)} onBlur={() => setHovered(null)}
                  className="group flex flex-col overflow-hidden rounded-xl border border-border bg-card text-left transition-all hover:-translate-y-0.5 hover:border-primary/60 hover:shadow-lg focus:outline-none focus-visible:ring-2 focus-visible:ring-primary">
                  <div className="relative aspect-[9/16] w-full bg-black">
                    <TemplatePreview t={t} playing={hovered === t.id} footage={footage[t.id]} />
                    <span className="absolute left-2 top-2"><PlatformBadge platform={t.platform} long={false} solid /></span>
                    {t.popular && <span className="absolute right-2 top-2 inline-flex items-center gap-1 rounded-full bg-amber-500/90 px-2 py-0.5 text-[10px] font-semibold text-black"><Flame size={10} /> Most used</span>}
                  </div>
                  <div className="flex flex-1 flex-col gap-1 p-3">
                    <span className="text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">{t.category} · {t.duration}s</span>
                    <span className="text-sm font-semibold leading-tight">{t.name}</span>
                    <span className="line-clamp-2 text-[11px] text-muted-foreground">{t.description}</span>
                    <span className="mt-auto pt-2 text-xs font-semibold text-primary group-hover:underline">Use this template →</span>
                  </div>
                </button>
              ))}
            </div>
          </section>
        )}
        {!loading && videoTemplates.length > 0 && (
          <div className="mb-3">
            <h2 className="text-base font-semibold">Setting presets</h2>
            <p className="text-xs text-muted-foreground">Only fill in the settings, then you go through Script, Voice and Video yourself.</p>
          </div>
        )}
        {loading ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {[0, 1, 2, 3, 4, 5].map((i) => <Skeleton key={i} className="h-52 w-full rounded-xl" />)}
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {presets.map((t) => (
              <div key={t.id} className={`${cardClass} border-t-2 border-t-primary/50 flex flex-col gap-4`}>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <div className="rounded-lg bg-primary/10 p-2 text-primary shrink-0"><LayoutTemplate size={16} /></div>
                    <h2 className="text-sm font-semibold truncate">{t.name}</h2>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    {t.popular && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 text-amber-400 text-xs px-2 py-0.5 shrink-0" title={`${t.use_count} projects started from it`}>
                        <Flame size={10} /> Most used
                      </span>
                    )}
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
                  onClick={() => applyTemplate(t)}
                  disabled={applying === t.id}
                  className="mt-auto relative overflow-hidden flex items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground shadow-md shadow-primary/30 hover:brightness-110 active:scale-95 transition-all disabled:opacity-50 before:absolute before:inset-0 before:bg-gradient-to-b before:from-white/15 before:to-transparent before:pointer-events-none"
                >
                  {applying === t.id
                    ? <><Loader2 size={13} className="animate-spin" /> Starting…</>
                    : <>Use Template <ArrowRight size={13} /></>}
                </button>
              </div>
            ))}

            {presets.length === 0 && (
              <div className="col-span-full">
                <EmptyState icon={LayoutTemplate} title="No templates yet" />
              </div>
            )}
          </div>
        )}
        </div>
      </div>
    </DashboardLayout>
  );
};

export default Templates;
