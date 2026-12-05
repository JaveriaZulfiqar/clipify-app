import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useNavigate } from "react-router-dom";
import {
  FolderPlus, Monitor, ArrowRight, ArrowLeft, Loader2, LayoutTemplate,
  Sparkles, Mic, Film, Music, Star, CheckCircle2, Palette,
} from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState } from "@/components/EmptyState";
import { Skeleton } from "@/components/ui/skeleton";
import { apiFetch } from "@/lib/apiClient";
import { startNewProject, updateCurrentProject, templateExtras } from "@/lib/projectStore";

const projectSchema = z.object({
  title: z.string().trim().min(1, "Project name is required").max(120, "Keep it under 120 characters"),
  platform: z.enum(["youtube", "facebook", "both"]),
  description: z.string().trim().max(500, "Keep it under 500 characters").optional(),
  target_date: z.string().optional(),
});

type ProjectForm = z.infer<typeof projectSchema>;

type ProjectResponse = {
  id: string;
  title: string;
  platform: string;
  job_id: string | null;
};

interface BrandKitLite {
  id: string;
  name: string;
}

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
  kind?: string;
  script_format?: string | null;
  caption_style?: string | null;
  caption_position?: string | null;
  caption_font?: string | null;
  transition?: string | null;
  sfx?: string | null;
}

const labelClass = "text-sm font-medium text-foreground mb-2 block";
const inputClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary";
const cardClass = "rounded-xl border border-border bg-card p-6";

const styleLabel: Record<string, string> = {
  storytelling: "Storytelling", listicle: "Listicle", news: "News",
  "cash-cow": "Cash-Cow", educational: "Educational", motivational: "Motivational",
};

const NewProject = () => {
  const navigate = useNavigate();
  const [serverError, setServerError] = useState("");
  const [step, setStep] = useState<"details" | "template">("details");
  const [templates, setTemplates] = useState<Template[]>([]);
  const [templatesLoading, setTemplatesLoading] = useState(false);
  const [applying, setApplying] = useState<string | null>(null);
  const [brandKits, setBrandKits] = useState<BrandKitLite[]>([]);
  const [brandKitId, setBrandKitId] = useState<string>("");

  const {
    register,
    handleSubmit,
    watch,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<ProjectForm>({
    resolver: zodResolver(projectSchema),
    defaultValues: { title: "", platform: "youtube", description: "", target_date: "" },
  });

  const platform = watch("platform");

  useEffect(() => {
    if (step !== "template" || templates.length > 0) return;
    setTemplatesLoading(true);
    apiFetch<Template[]>("/templates")
      .then(setTemplates)
      .catch(() => { /* template step still offers "start from scratch" */ })
      .finally(() => setTemplatesLoading(false));
  }, [step, templates.length]);

  useEffect(() => {
    apiFetch<BrandKitLite[]>("/brand-kits")
      .then(setBrandKits)
      .catch(() => { /* brand kit is optional — picker just stays empty */ });
  }, []);

  const onSubmit = async (data: ProjectForm) => {
    setServerError("");
    try {
      const project = await apiFetch<ProjectResponse>("/projects", {
        method: "POST",
        body: JSON.stringify({
          title: data.title,
          platform: data.platform,
          description: data.description?.trim() || undefined,
          target_date: data.target_date || undefined,
          brand_kit_id: brandKitId || undefined,
        }),
      });
      startNewProject({
        projectId: project.id,
        topic: "",
        platform: project.platform === "youtube" ? "YouTube Shorts" : project.platform === "facebook" ? "Facebook Reels" : undefined,
        projectPlatform: project.platform as "youtube" | "facebook" | "both",
        activePlatform: project.platform === "facebook" ? "facebook" : "youtube",
      });
      setStep("template");
    } catch (e: unknown) {
      setServerError(e instanceof Error ? e.message : "Could not create project");
    }
  };

  const applyTemplate = (t: Template) => {
    setApplying(t.id);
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
  };

  return (
    <DashboardLayout>
      <div className="flex h-full flex-col">
        <PageHeader
          icon={FolderPlus}
          title="New Project"
          subtitle={step === "details" ? "Name your project and pick a target platform" : "Pick a starting point"}
        />

        <div className="flex-1 overflow-y-auto px-6 py-5 animate-in fade-in slide-in-from-bottom-1 duration-300">
        <div className="mx-auto max-w-xl">

        {step === "details" && (
          <>
            <div className="flex items-center gap-2 mb-4 text-xs text-muted-foreground">
              <span className="flex items-center gap-1.5 text-primary font-medium"><span className="flex h-4 w-4 items-center justify-center rounded-full bg-primary/15 text-[10px]">1</span> Details</span>
              <span className="h-px w-6 bg-border" />
              <span className="flex items-center gap-1.5"><span className="flex h-4 w-4 items-center justify-center rounded-full bg-secondary text-[10px]">2</span> Starting point</span>
            </div>

            <form onSubmit={handleSubmit(onSubmit)} className={`${cardClass} border-t-2 border-t-primary/50`}>
              <div className="flex items-center gap-3 mb-5">
                <div className="rounded-lg bg-primary/10 p-2 text-primary"><FolderPlus size={16} /></div>
                <h2 className="text-base font-semibold text-foreground">Project Details</h2>
              </div>

              <div className="flex flex-col gap-5">
                <div>
                  <label className={labelClass}>Project Name</label>
                  <input
                    type="text"
                    className={inputClass}
                    placeholder="e.g. Top 5 AI tools for students"
                    {...register("title")}
                  />
                  {errors.title && <p className="text-xs text-red-400 mt-1">{errors.title.message}</p>}
                </div>

                <div>
                  <label className={labelClass}>
                    Description <span className="text-muted-foreground font-normal">(optional)</span>
                  </label>
                  <textarea
                    rows={3}
                    className={`${inputClass} resize-y`}
                    placeholder="What's this video about? Notes for your future self…"
                    {...register("description")}
                  />
                  {errors.description && <p className="text-xs text-red-400 mt-1">{errors.description.message}</p>}
                </div>

                <div>
                  <label className={labelClass}>
                    Target Publish Date <span className="text-muted-foreground font-normal">(optional)</span>
                  </label>
                  <input type="date" className={inputClass} min={new Date().toISOString().slice(0, 10)} {...register("target_date")} />
                </div>

                <div>
                  <Monitor size={16} className="text-primary mb-2" />
                  <label className={labelClass}>Target Platform</label>
                  <div className="flex gap-2">
                    {(["youtube", "facebook", "both"] as const).map((p) => (
                      <button
                        key={p}
                        type="button"
                        onClick={() => setValue("platform", p)}
                        className={`flex-1 flex items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors
                          ${platform === p ? "opt opt-on" : "opt"}`}
                      >
                        {p === "youtube" ? "YouTube Shorts" : p === "facebook" ? "Facebook Reels" : "Both"}
                      </button>
                    ))}
                  </div>
                  {platform === "both" ? (
                    <p className="mt-2 text-xs text-muted-foreground">
                      Tailored per platform: you'll generate a separate script, voice, and thumbnail for YouTube and Facebook — a toggle in Script/Voice/Video/Export lets you switch between them.
                    </p>
                  ) : (
                    <p className="mt-2 text-xs text-muted-foreground">
                      One video, optimized in tone for {platform === "youtube" ? "YouTube" : "Facebook"} — you can still publish this same video to your other connected platform later from the Publish page, no extra generation needed. Pick "Both" instead if you want separately tailored content per platform.
                    </p>
                  )}
                </div>

                {brandKits.length > 0 && (
                  <div>
                    <Palette size={16} className="text-primary mb-2" />
                    <label className={labelClass}>
                      Brand Kit <span className="text-muted-foreground font-normal">(optional)</span>
                    </label>
                    <select
                      className={inputClass}
                      value={brandKitId}
                      onChange={(e) => setBrandKitId(e.target.value)}
                    >
                      <option value="">None</option>
                      {brandKits.map((k) => (
                        <option key={k.id} value={k.id}>{k.name}</option>
                      ))}
                    </select>
                    <p className="mt-2 text-xs text-muted-foreground">
                      Your watermark and intro/outro get applied automatically when this project's video is assembled.
                    </p>
                  </div>
                )}
              </div>

              {serverError && (
                <div className="mt-4 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-400">
                  {serverError}
                </div>
              )}

              <button
                type="submit"
                disabled={isSubmitting}
                className="mt-6 w-full flex items-center justify-center gap-3 rounded-lg bg-gradient-to-r from-primary to-emerald-400 px-4 py-3 text-sm font-semibold text-primary-foreground hover:opacity-90 transition-opacity shadow-lg shadow-primary/25 disabled:opacity-50"
              >
                {isSubmitting
                  ? <><Loader2 size={16} className="animate-spin" /> Creating…</>
                  : <><span>Continue</span><ArrowRight size={16} /></>}
              </button>
            </form>
          </>
        )}

        {step === "template" && (
          <>
            <div className="flex items-center gap-2 mb-4 text-xs text-muted-foreground">
              <span className="flex items-center gap-1.5"><CheckCircle2 size={14} className="text-primary" /> Details</span>
              <span className="h-px w-6 bg-border" />
              <span className="flex items-center gap-1.5 text-primary font-medium"><span className="flex h-4 w-4 items-center justify-center rounded-full bg-primary/15 text-[10px]">2</span> Starting point</span>
            </div>

            <div className="flex items-center justify-between mb-4">
              <button
                onClick={() => setStep("details")}
                className="flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground transition-colors"
              >
                <ArrowLeft size={12} /> Back to details
              </button>
              <button
                onClick={() => navigate("/input")}
                className="flex items-center gap-1.5 text-xs text-primary hover:underline"
              >
                Skip — start from scratch <ArrowRight size={12} />
              </button>
            </div>

            {templatesLoading ? (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-44 w-full rounded-xl" />)}
              </div>
            ) : templates.length === 0 ? (
              <div className={cardClass}>
                <EmptyState
                  icon={LayoutTemplate}
                  title="No templates yet"
                  description="No problem — start from a blank project instead."
                />
                <button
                  onClick={() => navigate("/input")}
                  className="mt-4 w-full flex items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground hover:brightness-110 transition-all"
                >
                  Start from scratch <ArrowRight size={14} />
                </button>
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {templates.map((t) => (
                  <div key={t.id} className={`${cardClass} border-t-2 border-t-primary/50 flex flex-col gap-3 p-5`}>
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <div className="rounded-lg bg-primary/10 p-1.5 text-primary shrink-0"><LayoutTemplate size={14} /></div>
                        <h3 className="text-sm font-semibold truncate">{t.name}</h3>
                      </div>
                      {t.is_builtin && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-primary/10 text-primary text-xs px-2 py-0.5 shrink-0">
                          <Star size={10} /> Built-in
                        </span>
                      )}
                    </div>
                    {t.description && <p className="text-xs text-muted-foreground leading-relaxed">{t.description}</p>}
                    <div className="flex flex-wrap gap-1.5">
                      <span className="inline-flex items-center gap-1 rounded-md bg-secondary px-2 py-0.5 text-xs text-muted-foreground">
                        <Sparkles size={10} /> {styleLabel[t.style] ?? t.style}
                      </span>
                      <span className="inline-flex items-center gap-1 rounded-md bg-secondary px-2 py-0.5 text-xs text-muted-foreground">
                        <Mic size={10} /> {t.voice_gender}
                      </span>
                      <span className="inline-flex items-center gap-1 rounded-md bg-secondary px-2 py-0.5 text-xs text-muted-foreground">
                        <Film size={10} /> {t.duration}s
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
                      className="mt-auto flex items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all disabled:opacity-50"
                    >
                      {applying === t.id
                        ? <><Loader2 size={13} className="animate-spin" /> Starting…</>
                        : <>Use This Template <ArrowRight size={13} /></>}
                    </button>
                  </div>
                ))}
              </div>
            )}
          </>
        )}

        </div>
        </div>
      </div>
    </DashboardLayout>
  );
};

export default NewProject;
