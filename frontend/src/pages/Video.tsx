import { useState, useEffect, useRef } from "react";
import { loadPreferences } from "@/lib/preferences";
import { Link } from "react-router-dom";
import {
  Film, Sliders, Loader2, CheckCircle2, Download, AlertTriangle, FolderOpen,
  Mic, Scissors, Captions, Wand2, Clapperboard, Type, RefreshCw, ChevronDown, Search, Upload,
  AlignStartVertical, AlignCenterVertical, AlignEndVertical, Volume2,
  Repeat2,
} from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { PageHeader } from "@/components/PageHeader";
import { PipelineStepper } from "@/components/PipelineStepper";
import { Progress } from "@/components/ui/progress";
import { apiFetch, apiFetchBlob, apiFetchForm } from "@/lib/apiClient";
import { getCurrentProject, updateCurrentProject } from "@/lib/projectStore";
import { describePlaces } from "@/lib/reuse";
import { PlatformToggle } from "@/components/PlatformToggle";
import { openPipelineSocket } from "@/lib/pipelineSocket";
import { LANGUAGES } from "@/lib/languages";

const cardClass = "rounded-xl border border-border bg-card p-5";
const labelClass = "text-sm font-medium text-foreground mb-2 block";
const selectClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary";

// Kept in sync with backend/app/services/visual_effects.py's CAPTION_FONTS
// — the real families installed in the render container (Dockerfile), not
// aliases fontconfig would silently substitute.
const CAPTION_FONTS = ["DejaVu Sans", "DejaVu Serif", "DejaVu Sans Mono", "Poppins", "Bebas Neue"];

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
  platform?: string | null;
  created_at: string;
}

interface RenderQuality {
  stock_scenes?: number;
  ai_scenes?: number;
  fallback_scenes?: number;
  footage_plan?: boolean;
  captions_fixed?: number;
  caption_match?: number | null;
  length_gap_s?: number | null;
  pace_warning?: string | null;
  validation?: { passed: boolean; problems: string[] } | null;
}

interface SceneItem {
  index: number;
  start: number;
  end: number;
  text: string;
}

interface ProblemItem {
  start: number;
  end: number;
  reason: string;
  scene_index: number | null;
  prompt: string;
}

interface RegenTaskStatus {
  task_id: string;
  status: "PENDING" | "STARTED" | "SUCCESS" | "FAILURE";
  artifact_id?: string | null;
  error?: string | null;
  checks?: { passed: boolean; audio_identical: boolean; duration_delta: number } | null;
}

const fmtTime = (t: number) => {
  const m = Math.floor(t / 60);
  const s = (t % 60).toFixed(1);
  return `${m}:${s.padStart(4, "0")}`;
};

const STAGE_PROGRESS: Record<string, number> = {
  input: 5, script: 20, voice: 35, assembly: 65, editing: 85, visual_improvement: 95, done: 100,
};

// The backend only reports one coarse "assembly" stage for the whole
// multi-minute render, which used to leave the user staring at a static
// spinner the entire time. This rotates through what's actually happening
// under the hood so the wait reads as progress instead of a stall — same
// idea as the step-by-step "generating…" sequences most AI video/image
// tools show today.
const RENDER_BEATS: { icon: typeof Mic; text: string }[] = [
  { icon: Mic,          text: "Listening to your voiceover…" },
  { icon: Scissors,     text: "Cutting scenes to the pacing…" },
  { icon: Clapperboard, text: "Pulling in stock footage…" },
  { icon: Captions,     text: "Syncing captions to every word…" },
  { icon: Wand2,        text: "Adding color grading and polish…" },
  { icon: Film,         text: "Encoding your reel…" },
];

const Video = () => {
  const project = getCurrentProject();
  // Set by Templates.tsx — read once as the initial value (useState
  // initializers only run on first render) rather than defaulting to the
  // same flat 0/1/1/true every time.
  const [brightness, setBrightness] = useState(() => project?.brightness ?? 0);
  const [contrast, setContrast] = useState(() => project?.contrast ?? 1);
  const [saturation, setSaturation] = useState(() => project?.saturation ?? 1);
  const [zoom, setZoom] = useState(() => project?.zoom ?? true);
  // A ready-made video template's look is the starting point (projectStore.templateExtras); otherwise the usual defaults.
  const look = getCurrentProject()?.videoLook;
  const [captionStyle, setCaptionStyle] = useState<"bold" | "classic">(look?.captionStyle ?? "bold");
  const [captionPosition, setCaptionPosition] = useState<"top" | "middle" | "bottom">(look?.captionPosition ?? "bottom");
  const [transition, setTransition] = useState<"none" | "crossfade">(look?.transition ?? "none");
  // A short synthesised sound on every scene cut ("" = none). The list comes from the server so only files that exist are offered.
  const [sfx, setSfx] = useState(look?.sfx ?? "");
  const [sfxVolume, setSfxVolume] = useState(50);
  const [sfxOptions, setSfxOptions] = useState<{ key: string; label: string; hint: string }[]>([]);
  const [sfxPlaying, setSfxPlaying] = useState(false);
  const sfxAudioRef = useRef<HTMLAudioElement | null>(null);
  useEffect(() => {
    apiFetch<{ key: string; label: string; hint: string }[]>("/video/sfx").then(setSfxOptions).catch(() => setSfxOptions([]));
  }, []);
  const previewSfx = async () => {
    if (!sfx) return;
    try {
      const blob = await apiFetchBlob(`/video/sfx-preview/${sfx}`);
      sfxAudioRef.current?.pause();
      const audio = new Audio(URL.createObjectURL(blob));
      audio.volume = Math.min(1, 0.2 + sfxVolume / 100 * 0.8);
      audio.onended = () => setSfxPlaying(false);
      sfxAudioRef.current = audio;
      await audio.play();
      setSfxPlaying(true);
    } catch { setSfxPlaying(false); }
  };
  // "" means "use the style's own default" — server-side (visual_effects.py)
  // fills that in; only sent as an override once the user actually picks one.
  const [captionFont, setCaptionFont] = useState(look?.captionFont ?? "");
  const [captionFontSize, setCaptionFontSize] = useState<number | "">("");
  // Defaults to the voiceover's own language — same-language captions,
  // today's behavior. Changing it to something else translates the
  // captions (tasks.py::assemble_video), independent of the spoken voice.
  const [subtitleLanguage, setSubtitleLanguage] = useState(() => getCurrentProject()?.language ?? "en");
  const [aiVideoScenes, setAiVideoScenes] = useState(false);
  const [presenterStyle, setPresenterStyle] = useState<"" | "avatar" | "photoreal">("");
  // The saved default presenter is the starting choice (faceless unless the person picked another in their preferences).
  useEffect(() => {
    loadPreferences().then((p) => { if (p?.default_presenter === "avatar" || p?.default_presenter === "photoreal") setPresenterStyle(p.default_presenter); });
  }, []);
  const [presenterFast, setPresenterFast] = useState(false);
  // The cartoon presenter's character pack: "" = a random look for each video, or a fixed character kept across videos.
  const [presenterCharacter, setPresenterCharacter] = useState("");
  const [characters, setCharacters] = useState<{ key: string; label: string; skin: string; hair: string; shirt: string }[]>([]);
  useEffect(() => {
    apiFetch<typeof characters>("/video/presenter-characters").then(setCharacters).catch(() => setCharacters([]));
  }, []);
  const [jobId, setJobId] = useState<string | null>(null);
  const [status, setStatus] = useState<StatusResponse | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [videoUrl, setVideoUrl] = useState("");
  const [beatIndex, setBeatIndex] = useState(0);
  const [liveMessage, setLiveMessage] = useState<string | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const beatRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const wsCleanupRef = useRef<(() => void) | null>(null);
  const isDual = project?.projectPlatform === "both";
  const [platform, setPlatform] = useState<string>(() => project?.activePlatform ?? "youtube");

  // Scene-by-scene editor — lets a user redo just one part of an already-
  // assembled video ("this footage doesn't fit, try this instead") instead
  // of re-rendering the whole thing from scratch. Loaded once a video is on
  // screen; edited scene text doubles as the search/generation prompt for
  // that scene's replacement footage.
  const [scenes, setScenes] = useState<SceneItem[]>([]);
  const [quality, setQuality] = useState<RenderQuality | null>(null);
  const [sceneEdits, setSceneEdits] = useState<Record<number, string>>({});
  const [problems, setProblems] = useState<ProblemItem[] | null>(null);
  const [scanning, setScanning] = useState(false);
  const [fixingKey, setFixingKey] = useState<string | null>(null);
  const [customFile, setCustomFile] = useState<File | null>(null);
  const [regenChecks, setRegenChecks] = useState<RegenTaskStatus["checks"]>(null);
  const [regeneratingIndex, setRegeneratingIndex] = useState<number | null>(null);
  const [regenError, setRegenError] = useState("");
  const [showCustomRange, setShowCustomRange] = useState(false);
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");
  const [customPrompt, setCustomPrompt] = useState("");
  const [customRegenerating, setCustomRegenerating] = useState(false);
  const [customAi, setCustomAi] = useState(false);
  const regenPollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  // What the person needs to see after "Regenerate": a running clock while it
  // works, then the player jumps to the replaced section and plays it.
  const [regenElapsed, setRegenElapsed] = useState<number | null>(null);
  const [regenRange, setRegenRange] = useState<{ start: number; end: number } | null>(null);
  const regenTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const playerRef = useRef<HTMLVideoElement | null>(null);
  const pendingSeekRef = useRef<{ start: number; end: number } | null>(null);
  const watchRangeRef = useRef<{ start: number; end: number } | null>(null);

  useEffect(() => () => {
    if (pollRef.current) clearInterval(pollRef.current);
    if (beatRef.current) clearInterval(beatRef.current);
    if (wsCleanupRef.current) wsCleanupRef.current();
    if (regenPollRef.current) clearInterval(regenPollRef.current);
  }, []);

  const loadScenes = async () => {
    if (!project?.projectId) return;
    try {
      const res = await apiFetch<{ artifact_id: string; scenes: SceneItem[]; quality?: RenderQuality | null }>(
        `/video/scenes?project_id=${project.projectId}&platform=${platform}`
      );
      setScenes(res.scenes);
      setQuality(res.quality ?? null);
      setSceneEdits(Object.fromEntries(res.scenes.map((s) => [s.index, s.text])));
    } catch {
      setQuality(null);
      setScenes([]); // no assembled video yet, or it predates scene tracking — fine, editor just stays hidden
    }
  };

  const playRange = (r: { start: number; end: number }) => {
    const v = playerRef.current;
    if (!v) return;
    watchRangeRef.current = r;
    v.currentTime = Math.max(r.start - 0.4, 0);
    void v.play().catch(() => { /* autoplay blocked — the Replay button still works */ });
    v.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  const pollRegenTask = (taskId: string, onDone: () => void, range?: { start: number; end: number }) => {
    if (regenTimerRef.current) clearInterval(regenTimerRef.current);
    setRegenRange(null);
    setRegenElapsed(0);
    regenTimerRef.current = setInterval(() => setRegenElapsed((t) => (t === null ? t : t + 1)), 1000);
    regenPollRef.current = setInterval(async () => {
      try {
        const s = await apiFetch<RegenTaskStatus>(`/export/task/${taskId}/status`);
        if (s.status === "SUCCESS" || s.status === "FAILURE") {
          if (regenPollRef.current) clearInterval(regenPollRef.current);
          if (regenTimerRef.current) clearInterval(regenTimerRef.current);
          setRegenElapsed(null);
          onDone();
          setRegenChecks(s.status === "SUCCESS" ? s.checks ?? null : null);
          if (s.status === "SUCCESS" && project?.projectId && s.artifact_id) {
            const blob = await apiFetchBlob(`/projects/${project.projectId}/versions/${s.artifact_id}/download`);
            if (range) { pendingSeekRef.current = range; setRegenRange(range); }
            setVideoUrl(URL.createObjectURL(blob));
            await loadScenes();
          } else if (s.status === "FAILURE") {
            setRegenError(s.error || "Could not regenerate that segment");
          }
        }
      } catch (e: unknown) { console.error(e); }
    }, 3000);
  };

  const regenerateScene = async (index: number) => {
    if (!project?.projectId) return;
    setRegenError("");
    setRegeneratingIndex(index);
    try {
      const res = await apiFetch<{ task_id: string; status: string }>("/video/regenerate-scene", {
        method: "POST",
        body: JSON.stringify({
          project_id: project.projectId, platform, scene_index: index,
          prompt: sceneEdits[index] || null,
        }),
      });
      const sc = scenes.find((x) => x.index === index);
      pollRegenTask(res.task_id, () => setRegeneratingIndex(null), sc ? { start: sc.start, end: sc.end } : undefined);
    } catch (e: unknown) {
      setRegeneratingIndex(null);
      setRegenError(e instanceof Error ? e.message : "Could not start regeneration");
    }
  };

  const scanProblems = async () => {
    if (!project?.projectId) return;
    setRegenError("");
    setScanning(true);
    try {
      const res = await apiFetch<{ problems: ProblemItem[] }>(`/video/problems?project_id=${project.projectId}&platform=${platform}`);
      setProblems(res.problems);
    } catch (e: unknown) {
      setRegenError(e instanceof Error ? e.message : "Could not scan the video");
    } finally {
      setScanning(false);
    }
  };

  const problemKey = (p: ProblemItem) => `${p.start}-${p.end}`;

  const fixProblem = async (p: ProblemItem) => {
    if (!project?.projectId) return;
    setRegenError("");
    setFixingKey(problemKey(p));
    try {
      const res = await apiFetch<{ task_id: string; status: string }>("/video/regenerate-scene", {
        method: "POST",
        body: JSON.stringify({
          project_id: project.projectId, platform, start: p.start, end: p.end,
          prompt: p.prompt || "relevant, high quality footage",
        }),
      });
      pollRegenTask(res.task_id, () => { setFixingKey(null); setProblems(null); }, { start: p.start, end: p.end });
    } catch (e: unknown) {
      setFixingKey(null);
      setRegenError(e instanceof Error ? e.message : "Could not start the fix");
    }
  };

  const replaceWithUpload = async (start: number, end: number, file: File, key: string) => {
    if (!project?.projectId) return;
    setRegenError("");
    setFixingKey(key);
    try {
      const form = new FormData();
      form.append("project_id", project.projectId);
      form.append("start", String(start));
      form.append("end", String(end));
      if (platform) form.append("platform", platform);
      form.append("file", file);
      const res = await apiFetchForm<{ task_id: string; status: string }>("/video/replace-range", form);
      pollRegenTask(res.task_id, () => { setFixingKey(null); setProblems(null); setCustomFile(null); }, { start, end });
    } catch (e: unknown) {
      setFixingKey(null);
      setRegenError(e instanceof Error ? e.message : "Could not upload that clip");
    }
  };

  const regenerateCustomRange = async () => {
    if (!project?.projectId) return;
    const start = Number(customStart);
    const end = Number(customEnd);
    if (!customPrompt.trim() || Number.isNaN(start) || Number.isNaN(end) || end <= start) {
      setRegenError("Enter the From and To seconds and describe what this part should show.");
      return;
    }
    setRegenError("");
    setCustomRegenerating(true);
    try {
      const res = await apiFetch<{ task_id: string; status: string }>("/video/regenerate-scene", {
        method: "POST",
        body: JSON.stringify({ project_id: project.projectId, platform, start, end, prompt: customPrompt.trim(), ai_video_scenes: customAi }),
      });
      pollRegenTask(res.task_id, () => setCustomRegenerating(false), { start, end });
    } catch (e: unknown) {
      setCustomRegenerating(false);
      setRegenError(e instanceof Error ? e.message : "Could not start regeneration");
    }
  };

  // Opens (or re-opens) the live-status socket for a job — closes any prior
  // connection first so switching platforms or restarting assembly never
  // leaves a stale socket updating text for the wrong job.
  const connectLive = (id: string) => {
    if (wsCleanupRef.current) wsCleanupRef.current();
    setLiveMessage(null);
    wsCleanupRef.current = openPipelineSocket(id, (evt) => {
      setLiveMessage(evt.message);
      if (evt.stage === "done" || evt.stage === "failed") {
        if (wsCleanupRef.current) { wsCleanupRef.current(); wsCleanupRef.current = null; }
      }
    });
  };

  const isRendering = status?.status === "pending" || status?.status === "running";

  useEffect(() => {
    if (!isRendering) {
      if (beatRef.current) { clearInterval(beatRef.current); beatRef.current = null; }
      return;
    }
    if (beatRef.current) return;
    beatRef.current = setInterval(() => setBeatIndex((i) => (i + 1) % RENDER_BEATS.length), 3200);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isRendering]);

  useEffect(() => {
    // Consumed once above — clear so a later unrelated visit doesn't
    // silently reapply a stale template's visual settings.
    if (project?.brightness !== undefined || project?.contrast !== undefined || project?.saturation !== undefined || project?.zoom !== undefined) {
      updateCurrentProject({ brightness: undefined, contrast: undefined, saturation: undefined, zoom: undefined });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Restore an in-progress or already-finished assembly on page load —
  // without this, refreshing mid-render lost all visibility into the job
  // (the "Assemble Video" button re-enabled with no sign anything was
  // running), which is exactly what let a stuck/crashed render on the
  // backend get silently re-submitted as a duplicate a second time.
  const restoreForPlatform = async (projectId: string) => {
    try {
      const pipe = await apiFetch<{ job_id: string; current_stage: string; status: JobStatus }>(`/pipeline/by-project/${projectId}`);
      // "done" = the render finished and the pipeline closed; an earlier video reopened for reuse is in that state
      if (pipe.current_stage !== "assembly" && pipe.current_stage !== "done") return;
      setJobId(pipe.job_id);
      setStatus({ job_id: pipe.job_id, status: pipe.status, current_stage: "assembly" });
      if (pipe.status === "complete") {
        loadResult(pipe.job_id);
      } else if (pipe.status === "pending" || pipe.status === "running") {
        pollRef.current = setInterval(() => pollStatus(pipe.job_id), 5000);
        connectLive(pipe.job_id);
      }
    } catch { /* no pipeline yet for this project — fine, fresh form */ }
  };

  useEffect(() => {
    if (!project?.projectId) return;
    restoreForPlatform(project.projectId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [project?.projectId]);

  const changePlatform = (p: string) => {
    setPlatform(p);
    updateCurrentProject({ activePlatform: p as "youtube" | "facebook" });
    if (pollRef.current) { clearInterval(pollRef.current); pollRef.current = null; }
    if (wsCleanupRef.current) { wsCleanupRef.current(); wsCleanupRef.current = null; }
    setLiveMessage(null);
    setVideoUrl("");
    setStatus(null);
    setJobId(null);
    setError("");
    setScenes([]);
    setRegenError("");
    if (project?.projectId) restoreForPlatform(project.projectId);
  };

  const startAssembly = async () => {
    if (!project?.projectId) { setError("Start or open a project first — video assembly needs one to attach to."); return; }
    setError("");
    setVideoUrl("");
    setSubmitting(true);
    try {
      const res = await apiFetch<{ job_id: string; task_id: string; status: string }>("/video/assemble", {
        method: "POST",
        body: JSON.stringify({
          project_id: project.projectId, brightness, contrast, saturation, zoom,
          caption_style: captionStyle, caption_position: captionPosition, platform,
          caption_font: captionFont || null, caption_font_size: captionFontSize || null,
          ai_video_scenes: aiVideoScenes, subtitle_language: subtitleLanguage,
          presenter_style: presenterStyle || null,
          presenter_fast: presenterStyle === "photoreal" && presenterFast,
          presenter_character: presenterStyle === "avatar" ? presenterCharacter || null : null,
          transition,
          sfx: sfx || "none", sfx_volume: sfxVolume,
        }),
      });
      setJobId(res.job_id);
      setStatus({ job_id: res.job_id, status: "pending", current_stage: "assembly" });
      pollRef.current = setInterval(() => pollStatus(res.job_id), 5000);
      connectLive(res.job_id);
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
      // "assembly" and export-variant artifacts (Export page's aspect-ratio
      // re-encodes) share type "video" but are independently versioned — a
      // filter on type alone could pick an older export variant over the
      // video that was actually just rendered here. Match Export.tsx's own
      // (correct) filter.
      const latest = versions
        .filter((a) => a.type === "video" && a.stage === "assembly" && (!isDual || !a.platform || a.platform === platform))
        .sort((a, b) => b.version_number - a.version_number)[0];
      if (!latest) return;
      const blob = await apiFetchBlob(`/projects/${project.projectId}/versions/${latest.id}/download`);
      setVideoUrl(URL.createObjectURL(blob));
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Video finished but could not be loaded for preview");
    }
  };

  // Fires once the assembled video is on screen (fresh render, page reload
  // restore, or a platform switch that lands on an already-finished one) —
  // same trigger Export.tsx uses for its captions editor.
  useEffect(() => {
    if (videoUrl) loadScenes();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [videoUrl]);

  const handleDownload = () => {
    if (!videoUrl) return;
    const a = document.createElement("a");
    a.href = videoUrl;
    a.download = "clipify-reel.mp4";
    a.click();
  };

  return (
    <DashboardLayout>
      <div className="flex h-full flex-col">
        <PageHeader
          icon={Film}
          title="Video Assembly"
          subtitle="Turns your voiceover into a captioned, faceless reel"
          stepper={<PipelineStepper current="video" />}
          actions={
            <>
              {isDual && <PlatformToggle value={platform as "youtube" | "facebook"} onChange={changePlatform} />}
              <button
                onClick={startAssembly}
                disabled={submitting || !project?.projectId || isRendering}
                className="relative overflow-hidden flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground shadow-md shadow-primary/30 hover:brightness-110 active:scale-95 transition-all disabled:opacity-50"
              >
                {submitting ? <><Loader2 size={13} className="animate-spin" /> Starting…</>
                  : isRendering
                  ? <><Loader2 size={13} className="animate-spin" /> Rendering…</>
                  : <><Film size={13} /> Assemble Video</>}
              </button>
            </>
          }
        />

        <div className="flex-1 overflow-y-auto px-6 py-5 animate-in fade-in slide-in-from-bottom-1 duration-300">
          {project?.reuseOf && (
            <div className="mb-4 flex items-start gap-3 rounded-lg border border-accent-2/30 bg-accent-2/10 p-3.5 text-sm text-foreground">
              <Repeat2 size={16} className="mt-0.5 shrink-0 text-accent-2" />
              <span>
                You are reusing <b>{project.reuseOf.title}</b>
                {project.reuseOf.published.length > 0 ? <>, already published to {describePlaces(project.reuseOf.published)}</> : <> (not published yet)</>}.
                {" "}Change any scene below and press Assemble Video to make a new version (the published one is kept), or go straight to Publish to post it again to the same or another account.
              </span>
            </div>
          )}
          {!project?.projectId && (
            <div className="mb-4 rounded-lg border border-primary/30 bg-primary/5 p-3.5 text-sm text-foreground flex items-center gap-3">
              <FolderOpen size={16} className="text-primary shrink-0" />
              <span>No project selected. <Link to="/new-project" className="text-primary hover:underline">Create one</Link> and generate a voiceover first.</span>
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className={`${cardClass} border-t-2 border-t-primary/50`}>
              <div className="flex items-center gap-3 mb-4">
                <div className="rounded-lg bg-primary/10 p-2 text-primary"><Sliders size={16} /></div>
                <h2 className="text-sm font-semibold">Visual Settings</h2>
              </div>
              <div className="flex flex-col gap-4">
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
                <div>
                  <div className="flex items-center gap-2 mb-2">
                    <Captions size={14} className="text-primary" />
                    <span className={labelClass + " mb-0"}>Caption Style</span>
                  </div>
                  <div className="flex gap-2">
                    {(["bold", "classic"] as const).map((s) => (
                      <button
                        key={s}
                        type="button"
                        onClick={() => setCaptionStyle(s)}
                        className={`flex-1 rounded-lg px-3 py-2 text-sm font-medium transition-colors
                          ${captionStyle === s ? "opt opt-on" : "opt"}`}
                      >
                        {s === "bold" ? "Bold word-by-word" : "Classic"}
                      </button>
                    ))}
                  </div>
                  <p className="mt-1.5 text-xs text-muted-foreground">
                    {captionStyle === "bold"
                      ? "Big captions that pop in a word or two at a time — the CapCut/TikTok look."
                      : "Smaller captions grouped into short phrases."}
                  </p>
                </div>
                <div>
                  <div className="flex items-center gap-2 mb-2">
                    <AlignCenterVertical size={14} className="text-primary" />
                    <span className={labelClass + " mb-0"}>Caption Position</span>
                  </div>
                  <div className="flex gap-2">
                    {([
                      { key: "top" as const, icon: AlignStartVertical },
                      { key: "middle" as const, icon: AlignCenterVertical },
                      { key: "bottom" as const, icon: AlignEndVertical },
                    ]).map(({ key, icon: Icon }) => (
                      <button
                        key={key}
                        type="button"
                        onClick={() => setCaptionPosition(key)}
                        className={`flex-1 flex items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium capitalize transition-colors
                          ${captionPosition === key ? "opt opt-on" : "opt"}`}
                      >
                        <Icon size={13} /> {key}
                      </button>
                    ))}
                  </div>
                </div>
                <div>
                  <p className="text-sm font-medium text-foreground mb-2">Transitions between scenes</p>
                  <div className="flex gap-2">
                    {([{ key: "none" as const, label: "Hard cuts" }, { key: "crossfade" as const, label: "Cross-fade" }]).map(({ key, label }) => (
                      <button
                        key={key}
                        type="button"
                        onClick={() => setTransition(key)}
                        className={`flex-1 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${transition === key ? "opt opt-on" : "opt"}`}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                  {transition === "crossfade" && <p className="text-[11px] text-muted-foreground mt-1.5">Smooth 0.2 s dissolves; the render takes a little longer (one extra encoding pass).</p>}
                </div>
                {sfxOptions.length > 0 && (
                  <div>
                    <p className="text-sm font-medium text-foreground mb-2">Sound on each cut</p>
                    <div className="flex flex-wrap gap-2">
                      {[{ key: "", label: "None", hint: "" }, ...sfxOptions].map(({ key, label }) => (
                        <button
                          key={key || "none"}
                          type="button"
                          onClick={() => setSfx(key)}
                          className={`rounded-lg px-3 py-2 text-sm font-medium transition-colors ${sfx === key ? "opt opt-on" : "opt"}`}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                    {sfx && (
                      <div className="mt-2 space-y-2">
                        <p className="text-[11px] text-muted-foreground">{sfxOptions.find((o) => o.key === sfx)?.hint} Made by our own sound code, so it is free to use.</p>
                        <div className="flex items-center gap-3">
                          <button type="button" onClick={previewSfx} className="flex shrink-0 items-center gap-1.5 rounded-lg bg-secondary px-3 py-1.5 text-xs font-semibold text-foreground hover:bg-secondary/80 active:scale-95 transition-all">
                            <Volume2 size={13} /> {sfxPlaying ? "Playing…" : "Hear it"}
                          </button>
                          <input type="range" min={10} max={100} step={5} value={sfxVolume} onChange={(e) => setSfxVolume(Number(e.target.value))} className="w-full accent-primary" aria-label="Sound effect volume" />
                          <span className="w-10 text-right text-xs tabular-nums text-muted-foreground">{sfxVolume}%</span>
                        </div>
                      </div>
                    )}
                  </div>
                )}
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <div className="flex items-center gap-2 mb-2">
                      <Type size={14} className="text-primary" />
                      <span className={labelClass + " mb-0"}>Font</span>
                    </div>
                    <select className={selectClass} value={captionFont} onChange={(e) => setCaptionFont(e.target.value)}>
                      <option value="">Default for style</option>
                      {CAPTION_FONTS.map((f) => (
                        <option key={f} value={f}>{f}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <div className="flex items-center justify-between mb-2">
                      <span className={labelClass + " mb-0"}>Font Size</span>
                      <span className="text-sm text-primary">{captionFontSize || "Auto"}</span>
                    </div>
                    <input
                      type="range" min="28" max="140" step="2"
                      value={captionFontSize || (captionStyle === "bold" ? 80 : 48)}
                      onChange={(e) => setCaptionFontSize(Number(e.target.value))}
                      className="w-full h-2 rounded-lg appearance-none cursor-pointer accent-primary mt-2.5"
                    />
                  </div>
                </div>
                <div>
                  <div className="flex items-center gap-2 mb-2">
                    <Captions size={14} className="text-primary" />
                    <span className={labelClass + " mb-0"}>Subtitle Language</span>
                  </div>
                  <select className={selectClass} value={subtitleLanguage} onChange={(e) => setSubtitleLanguage(e.target.value)}>
                    {LANGUAGES.map((l) => (
                      <option key={l.code} value={l.code}>{l.label}</option>
                    ))}
                  </select>
                  <p className="mt-1.5 text-xs text-muted-foreground">
                    {subtitleLanguage === (getCurrentProject()?.language ?? "en")
                      ? "Same as the voiceover — captions match what's spoken."
                      : `Captions are translated to ${LANGUAGES.find((l) => l.code === subtitleLanguage)?.label ?? subtitleLanguage}, independent of the spoken voice.`}
                  </p>
                </div>
                <div className="flex items-center justify-between">
                  <div>
                    <span className="text-sm font-medium text-foreground">AI-generated scenes</span>
                    <p className="mt-0.5 text-xs text-muted-foreground max-w-[220px]">
                      Free, best-effort — falls back to stock footage per scene if it's not available right now.
                    </p>
                  </div>
                  <button
                    onClick={() => setAiVideoScenes(!aiVideoScenes)}
                    className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors cursor-pointer ${aiVideoScenes ? "bg-primary" : "bg-secondary"}`}
                  >
                    <span className={`inline-block h-4 w-4 rounded-full bg-white transform transition-transform ${aiVideoScenes ? "translate-x-6" : "translate-x-1"}`} />
                  </button>
                </div>
                <div>
                  <span className="text-sm font-medium text-foreground">AI Presenter</span>
                  <p className="mt-0.5 mb-2 text-xs text-muted-foreground">
                    Adds a presenter in a corner card while the footage behind keeps changing every scene. Avatar-style is an animated cartoon whose mouth, blinks and head move with your voice; Photoreal is a real face lip-synced to your voice. Free. The video is auto-tagged as AI-generated when published.
                  </p>
                  <div className="flex gap-2">
                    {([
                      { key: "" as const, label: "Off" },
                      { key: "avatar" as const, label: "Avatar-style" },
                      { key: "photoreal" as const, label: "Photoreal (experimental)" },
                    ]).map(({ key, label }) => (
                      <button
                        key={key || "off"}
                        type="button"
                        onClick={() => setPresenterStyle(key)}
                        className={`flex-1 rounded-lg px-3 py-2 text-xs font-medium transition-colors
                          ${presenterStyle === key ? "opt opt-on" : "opt"}`}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                  {presenterStyle === "avatar" && characters.length > 0 && (
                    <div className="mt-2">
                      <p className="mb-1.5 text-[11px] text-muted-foreground">Character: keep the same presenter in every video, or let each video draw a new one.</p>
                      <div className="flex flex-wrap gap-2">
                        {[{ key: "", label: "Random", skin: "", hair: "", shirt: "" }, ...characters].map((c) => (
                          <button
                            key={c.key || "random"}
                            type="button"
                            onClick={() => setPresenterCharacter(c.key)}
                            aria-pressed={presenterCharacter === c.key}
                            className={`flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors ${presenterCharacter === c.key ? "opt opt-on" : "opt"}`}
                          >
                            {c.key && (
                              <span className="relative inline-block h-5 w-5 overflow-hidden rounded-full border border-black/10" style={{ background: c.shirt }}>
                                <span className="absolute left-1 top-0.5 h-3 w-3 rounded-full" style={{ background: c.skin }} />
                                <span className="absolute left-1 top-0 h-1.5 w-3 rounded-t-full" style={{ background: c.hair }} />
                              </span>
                            )}
                            {c.label}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                  {presenterStyle === "photoreal" && (
                    <p className="mt-2 rounded-lg border border-amber-500/30 bg-amber-500/10 p-2.5 text-[11px] text-amber-500">
                      Experimental, for testing and study only. The lip-sync model behind it (Wav2Lip) is licensed for research and non-commercial use,
                      so do not use this on videos that earn money. It also takes about 8 to 10 minutes for each minute of video. Avatar-style has no such limit.
                    </p>
                  )}
                  {presenterStyle === "photoreal" && (
                    <label className="mt-2 flex cursor-pointer items-start gap-2 text-xs text-muted-foreground">
                      <input type="checkbox" checked={presenterFast} onChange={(e) => setPresenterFast(e.target.checked)} className="mt-0.5" />
                      <span>
                        <span className="font-medium text-foreground">Faster, lower-quality lip-sync</span> — about 3× quicker to render; the face is a little softer and less smooth.
                      </span>
                    </label>
                  )}
                </div>
              </div>
            </div>

            {/* RIGHT — status / preview, so the render doesn't push settings off-screen */}
            <div className={`${cardClass} border-t-2 border-t-primary/50 flex flex-col`}>
              <div className="flex items-center gap-3 mb-4">
                <div className="rounded-lg bg-primary/10 p-2 text-primary"><Film size={16} /></div>
                <h2 className="text-sm font-semibold">Render Status</h2>
              </div>

              {!status && !videoUrl && (
                <div className="flex flex-1 flex-col items-center justify-center text-center gap-3 py-8">
                  <Film size={28} className="text-muted-foreground/40" />
                  <p className="text-sm text-muted-foreground">Your reel will render here</p>
                  <p className="text-xs text-amber-200/70 max-w-xs flex items-start gap-1.5 mt-1">
                    <AlertTriangle size={12} className="shrink-0 mt-0.5" />
                    Runs on CPU and can take several minutes — feel free to navigate away and check back.
                  </p>
                </div>
              )}

              {status && !videoUrl && status.status === "failed" && (
                <div className="flex flex-col gap-3">
                  <div className="flex items-center gap-3">
                    <AlertTriangle size={16} className="text-red-400 shrink-0" />
                    <div className="min-w-0">
                      <p className="text-sm font-medium">Rendering failed</p>
                      <p className="text-xs text-muted-foreground">Job {jobId}</p>
                    </div>
                  </div>
                </div>
              )}

              {status && !videoUrl && isRendering && (
                <div className="flex flex-col gap-4 py-2">
                  {/* Icon row — the beat currently "in progress" pulses and
                      leads in color, past beats sit dimmed/checked, future
                      ones stay quiet — so the wait reads as steady progress
                      through real work instead of one static spinner. */}
                  <div className="flex items-center justify-center gap-3">
                    {RENDER_BEATS.map((beat, i) => {
                      const Icon = beat.icon;
                      const isActive = i === beatIndex;
                      const isPast = i < beatIndex;
                      return (
                        <div
                          key={i}
                          className={`flex h-9 w-9 items-center justify-center rounded-full border transition-all duration-500 ${
                            isActive
                              ? "border-primary bg-primary/15 text-primary scale-110 animate-bounce"
                              : isPast
                              ? "border-primary/30 bg-primary/5 text-primary/50"
                              : "border-border text-muted-foreground/40"
                          }`}
                        >
                          <Icon size={15} />
                        </div>
                      );
                    })}
                  </div>
                  <p key={liveMessage ?? beatIndex} className="text-center text-sm font-medium text-foreground animate-in fade-in slide-in-from-bottom-1 duration-300">
                    {liveMessage ?? RENDER_BEATS[beatIndex].text}
                  </p>
                  <Progress value={STAGE_PROGRESS[status.current_stage] ?? 10} className="h-2" />
                  <p className="text-center text-xs text-muted-foreground">Job {jobId} · running on CPU, feel free to check back later</p>
                </div>
              )}

              {videoUrl && (
                <div className="flex flex-col gap-3">
                  <div className="flex items-center gap-2 text-primary">
                    <CheckCircle2 size={16} /> <span className="text-sm font-medium">Video ready</span>
                  </div>
                  <video
                    ref={playerRef}
                    controls
                    className="w-full rounded-lg max-h-64"
                    src={videoUrl}
                    onLoadedData={() => {
                      // Right after a regeneration: jump to the new section and play it.
                      if (pendingSeekRef.current) { const r = pendingSeekRef.current; pendingSeekRef.current = null; playRange(r); }
                    }}
                    onTimeUpdate={(e) => {
                      const r = watchRangeRef.current;
                      if (r && e.currentTarget.currentTime >= r.end + 0.4) { e.currentTarget.pause(); watchRangeRef.current = null; }
                    }}
                  />
                  {regenRange && (
                    <div className="flex flex-wrap items-center gap-2 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-600">
                      <CheckCircle2 size={13} />
                      <span>New footage added at {fmtTime(regenRange.start)}–{fmtTime(regenRange.end)}. The player plays just that section; the rest is unchanged.</span>
                      <button onClick={() => playRange(regenRange)} className="rounded-md bg-emerald-600 px-2 py-1 font-semibold text-white hover:brightness-110">Replay it</button>
                      <button onClick={() => setRegenRange(null)} className="text-muted-foreground hover:text-foreground">Dismiss</button>
                    </div>
                  )}
                  <div className="flex flex-wrap gap-2">
                    <button
                      onClick={handleDownload}
                      className="flex items-center gap-2 rounded-lg bg-primary px-3.5 py-2 text-xs font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all"
                    >
                      <Download size={13} /> Download MP4
                    </button>
                    <Link
                      to="/export"
                      className="flex items-center gap-2 rounded-lg border border-border bg-card px-3.5 py-2 text-xs text-foreground hover:bg-secondary active:scale-95 transition-all"
                    >
                      Export →
                    </Link>
                  </div>
                </div>
              )}
            </div>
          </div>

          {videoUrl && quality && (
            <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 rounded-lg border border-border bg-card px-3 py-2 text-xs text-muted-foreground">
              <span className="font-semibold text-foreground">Render check</span>
              <span>{(quality.stock_scenes ?? 0) + (quality.ai_scenes ?? 0)} of {scenes.length || (quality.stock_scenes ?? 0) + (quality.ai_scenes ?? 0) + (quality.fallback_scenes ?? 0)} scenes have real footage{quality.ai_scenes ? ` (${quality.ai_scenes} AI)` : ""}</span>
              {!!quality.fallback_scenes && <span className="text-amber-600">{quality.fallback_scenes} plain-colour fallback{quality.fallback_scenes > 1 ? "s" : ""} — change those below</span>}
              {quality.footage_plan === false && <span>footage chosen by keywords</span>}
              {quality.caption_match != null && <span>captions match the script {Math.round(quality.caption_match * 100)}%{quality.captions_fixed ? ` (${quality.captions_fixed} words corrected)` : ""}</span>}
              {quality.length_gap_s != null && quality.length_gap_s > 2 && <span className="text-amber-600">video and voice differ by {quality.length_gap_s}s</span>}
              {quality.pace_warning && <span className="text-amber-600">{quality.pace_warning}</span>}
              {quality.validation?.passed && <span>file check passed (1080×1920, 24 fps, sound present)</span>}
              {(quality.validation?.problems ?? []).map((p) => <span key={p} className="text-amber-600">{p}</span>)}
            </div>
          )}

          {videoUrl && (
            <div className={`${cardClass} border-t-2 border-t-primary/50 mt-4`}>
              <div className="flex items-center gap-3 mb-1">
                <div className="rounded-lg bg-primary/10 p-2 text-primary"><Scissors size={16} /></div>
                <h2 className="text-sm font-semibold">Change a section</h2>
              </div>
              <p className="text-xs text-muted-foreground">
                Choose the seconds you want to change and describe what you'd like to see instead. Only that part is replaced — the voiceover, captions and the rest of the video stay exactly as they are.
              </p>

              <div className="mt-3 flex flex-wrap items-end gap-3">
                <div>
                  <p className="mb-1 text-[11px] font-medium text-muted-foreground">From (sec)</p>
                  <div className="flex items-center gap-1.5">
                    <input value={customStart} onChange={(e) => setCustomStart(e.target.value)}
                      className="w-20 rounded-md border border-border bg-background px-2 py-1.5 text-xs" placeholder="2.5" />
                    <button type="button" onClick={() => setCustomStart((playerRef.current?.currentTime ?? 0).toFixed(1))}
                      className="rounded-md bg-secondary px-2 py-1.5 text-[11px] font-medium text-foreground hover:bg-secondary/80">Use player time</button>
                  </div>
                </div>
                <div>
                  <p className="mb-1 text-[11px] font-medium text-muted-foreground">To (sec)</p>
                  <div className="flex items-center gap-1.5">
                    <input value={customEnd} onChange={(e) => setCustomEnd(e.target.value)}
                      className="w-20 rounded-md border border-border bg-background px-2 py-1.5 text-xs" placeholder="8" />
                    <button type="button" onClick={() => setCustomEnd((playerRef.current?.currentTime ?? 0).toFixed(1))}
                      className="rounded-md bg-secondary px-2 py-1.5 text-[11px] font-medium text-foreground hover:bg-secondary/80">Use player time</button>
                  </div>
                </div>
                <p className="pb-1.5 text-[11px] text-muted-foreground">Tip: pause the video above at the moment you want, then tap "Use player time".</p>
              </div>

              <textarea
                className="mt-3 w-full rounded-md border border-border bg-background px-3 py-2 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                rows={3}
                value={customPrompt}
                onChange={(e) => setCustomPrompt(e.target.value)}
                placeholder="What should this part show? e.g. “a drone shot over a snowy mountain at sunrise” or “a busy city street at night”"
              />

              <label className="mt-2 flex cursor-pointer items-start gap-2 text-xs text-muted-foreground">
                <input type="checkbox" checked={customAi} onChange={(e) => setCustomAi(e.target.checked)} className="mt-0.5" />
                <span>
                  <span className="font-medium text-foreground">Create it with AI</span> — makes new footage from your description (slower, limited free daily AI quota). Off: finds matching real stock footage that looks different from what's there now.
                </span>
              </label>

              <div className="mt-3 flex flex-wrap items-center gap-2">
                <button
                  onClick={regenerateCustomRange}
                  disabled={customRegenerating || fixingKey !== null}
                  className="flex items-center gap-1.5 rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all disabled:opacity-50"
                >
                  {customRegenerating
                    ? <><Loader2 size={12} className="animate-spin" /> Changing…</>
                    : <><RefreshCw size={12} /> Change this section</>}
                </button>
                <span className="text-[11px] text-muted-foreground">or</span>
                <label className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-border bg-card px-3 py-2 text-xs font-medium text-foreground hover:bg-secondary">
                  <Upload size={12} /> {customFile ? customFile.name.slice(0, 28) : "Use my own clip"}
                  <input type="file" accept="video/*" className="hidden" onChange={(e) => setCustomFile(e.target.files?.[0] ?? null)} />
                </label>
                {customFile && (
                  <button
                    onClick={() => {
                      const st = Number(customStart), en = Number(customEnd);
                      if (Number.isNaN(st) || Number.isNaN(en) || en <= st) { setRegenError("Enter a valid From and To (seconds) first."); return; }
                      replaceWithUpload(st, en, customFile, "custom-upload");
                    }}
                    disabled={fixingKey !== null || customRegenerating}
                    className="flex items-center gap-1.5 rounded-lg bg-primary px-3 py-2 text-xs font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all disabled:opacity-50"
                  >
                    {fixingKey === "custom-upload" ? <><Loader2 size={12} className="animate-spin" /> Replacing…</> : <><Upload size={12} /> Put my clip there</>}
                  </button>
                )}
              </div>

              <div className="mt-4 flex flex-wrap items-center gap-2">
                <button
                  onClick={scanProblems}
                  disabled={scanning || fixingKey !== null}
                  className="flex items-center gap-1.5 rounded-lg bg-secondary px-3 py-1.5 text-xs font-semibold text-foreground hover:bg-secondary/80 active:scale-95 transition-all disabled:opacity-50"
                >
                  {scanning ? <><Loader2 size={12} className="animate-spin" /> Scanning…</> : <><Search size={12} /> Find problem sections</>}
                </button>
                {problems !== null && problems.length === 0 && (
                  <span className="flex items-center gap-1.5 text-xs text-emerald-500"><CheckCircle2 size={12} /> No black, blank, frozen or blurry sections found.</span>
                )}
              </div>
              {problems !== null && problems.length > 0 && (
                <div className="mt-2 divide-y divide-border rounded-lg border border-amber-500/40 bg-amber-500/5">
                  {problems.map((p) => {
                    const key = problemKey(p);
                    return (
                      <div key={key} className="flex flex-wrap items-center gap-2 px-3 py-2.5">
                        <AlertTriangle size={13} className="shrink-0 text-amber-500" />
                        <span className="w-24 shrink-0 font-mono text-[11px] text-muted-foreground">{fmtTime(p.start)}–{fmtTime(p.end)}</span>
                        <span className="min-w-[140px] flex-1 text-xs text-foreground">{p.reason}</span>
                        <button
                          onClick={() => fixProblem(p)}
                          disabled={fixingKey !== null}
                          className="flex shrink-0 items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all disabled:opacity-50"
                        >
                          {fixingKey === key ? <><Loader2 size={12} className="animate-spin" /> Fixing…</> : <><RefreshCw size={12} /> Replace footage</>}
                        </button>
                        <label className={`flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg border border-border bg-card px-3 py-1.5 text-xs font-medium text-foreground hover:bg-secondary ${fixingKey !== null ? "pointer-events-none opacity-50" : ""}`}>
                          <Upload size={12} /> Use my clip
                          <input
                            type="file" accept="video/*" className="hidden"
                            onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) replaceWithUpload(p.start, p.end, f, key); }}
                          />
                        </label>
                      </div>
                    );
                  })}
                </div>
              )}

              {regenElapsed !== null && (
                <p className="mt-2 flex items-center gap-1.5 text-xs text-muted-foreground">
                  <Loader2 size={12} className="animate-spin" />
                  Working… {Math.floor(regenElapsed / 60)}:{String(regenElapsed % 60).padStart(2, "0")} — usually 1 to 3 minutes (longer videos take longer). When it finishes, the player above jumps to the new section and plays it.
                </p>
              )}
              {regenError && <p className="mt-2 text-xs text-red-400">{regenError}</p>}
              {regenChecks?.passed && !regenError && (
                <p className="mt-2 flex items-center gap-1.5 text-xs text-emerald-500">
                  <CheckCircle2 size={12} /> Checked: voiceover identical, length unchanged, rest of the video matches the original.
                </p>
              )}
            </div>
          )}

          {error && (
            <div className="mt-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">{error}</div>
          )}
        </div>
      </div>
    </DashboardLayout>
  );
};

export default Video;
