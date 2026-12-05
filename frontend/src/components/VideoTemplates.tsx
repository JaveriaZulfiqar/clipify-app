import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CheckCircle2, Circle, Clapperboard, Loader2, Mic, Music, Play, Sparkles, Wand2, X, XCircle, Zap } from "lucide-react";
import { apiFetch, apiFetchBlob } from "@/lib/apiClient";
import { startNewProject, updateCurrentProject, templateExtras } from "@/lib/projectStore";
import { PlatformBadge } from "@/components/PlatformBadge";

/** A ready-made video template (templates.kind = "video", migration 0022). */
export interface VideoTemplate {
  id: string; name: string; description: string | null; platform: string; category: string | null;
  style: string; tone: string; duration: string;
  voice_gender: string; voice_pitch: string; voice_speed: string; bg_music: boolean; music_style: string | null;
  brightness: number; contrast: number; saturation: number; zoom: boolean;
  script_format: string | null; example_topic: string | null;
  caption_style: string | null; caption_position: string | null; caption_font: string | null;
  transition: string | null; sfx: string | null; accent: string | null; preview_url: string | null;
  popular: boolean;
}

// The browser cannot load the server's caption fonts, so the preview uses the closest look (it is a style preview, not the render).
const FONT_LOOK: Record<string, string> = {
  "Bebas Neue": "Anton, Impact, 'Arial Narrow', sans-serif",
  Poppins: "Sora, Inter, sans-serif",
  "DejaVu Serif": "Georgia, 'Times New Roman', serif",
  "DejaVu Sans": "Inter, Verdana, sans-serif",
  "DejaVu Sans Mono": "'Courier New', monospace",
};

function prefersReducedMotion() {
  return typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
}

/** A short real clip for a template card, streamed from Pexels (GET /templates/previews). */
export interface TemplateFootage { video: string; poster: string | null; credit: string; page: string }

/** The designed title on a card, in the template's own type style, like a finished video's opening frame. */
function TemplateTitle({ t, accent }: { t: VideoTemplate; accent: string }) {
  const text = (t.example_topic || t.name).replace(/\.$/, "");
  const shadow = "0 2px 12px rgba(0,0,0,.55)";
  switch (t.category) {
    case "News":
      return (
        <div className="w-full">
          <span className="inline-block bg-red-600 px-2 py-0.5 text-[10px] font-extrabold uppercase tracking-[0.18em] text-white">Breaking</span>
          <p className="bg-black/75 px-2 py-1.5 text-[13px] font-bold leading-tight text-white" style={{ fontFamily: "Sora, Inter, sans-serif" }}>{text}</p>
        </div>
      );
    case "Story":
      return (
        <div className="text-center" style={{ textShadow: shadow }}>
          <p className="text-[10px] font-medium uppercase tracking-[0.3em] text-white/85">Story time</p>
          <p className="mt-1 text-[19px] italic leading-[1.05] text-white" style={{ fontFamily: "Georgia, 'Times New Roman', serif" }}>{text}</p>
        </div>
      );
    case "Motivation":
      return (
        <div className="text-center" style={{ textShadow: shadow }}>
          <p className="text-[21px] italic leading-[1.05] text-white" style={{ fontFamily: "Georgia, 'Times New Roman', serif" }}>{text}</p>
          <span className="mx-auto mt-2 block h-px w-10 bg-white/80" />
          <p className="mt-1.5 text-[9px] uppercase tracking-[0.3em] text-white/85">Daily motivation</p>
        </div>
      );
    case "Tutorial":
      return (
        <div style={{ textShadow: shadow }}>
          <span className="inline-block rounded-sm px-1.5 py-0.5 text-[10px] font-extrabold uppercase tracking-wider text-black" style={{ background: "#facc15", textShadow: "none" }}>How to</span>
          <p className="mt-1 text-[17px] font-extrabold leading-[1.05] text-white" style={{ fontFamily: "Sora, Inter, sans-serif" }}>{text.replace(/^how to /i, "")}</p>
        </div>
      );
    case "Mystery":
      return (
        <div className="text-center" style={{ textShadow: shadow }}>
          <p className="text-[9px] uppercase tracking-[0.35em] text-white/80" style={{ fontFamily: "'Courier New', monospace" }}>Case file 07</p>
          <p className="mt-1 text-[16px] uppercase leading-tight tracking-[0.12em] text-white" style={{ fontFamily: "Georgia, serif" }}>{text}</p>
        </div>
      );
    case "Business":
      return (
        <div style={{ textShadow: shadow }}>
          <p className="text-[18px] font-extrabold leading-[1.05] text-white" style={{ fontFamily: "Sora, Inter, sans-serif" }}>{text}</p>
          <span className="mt-1.5 inline-block rounded-full px-2.5 py-0.5 text-[10px] font-bold text-white" style={{ background: accent, textShadow: "none" }}>Order now</span>
        </div>
      );
    default: {
      // Facts: the countdown number big, or a "Did you know?" bubble for the Facebook version.
      if (/did you know/i.test(t.name)) {
        return (
          <div>
            <span className="inline-block rounded-2xl rounded-bl-sm bg-white px-2.5 py-1 text-[12px] font-extrabold text-slate-900">Did you know?</span>
            <p className="mt-1.5 text-[17px] font-extrabold leading-[1.05] text-white" style={{ fontFamily: "Sora, Inter, sans-serif", textShadow: shadow }}>{text}</p>
          </div>
        );
      }
      return (
        <div className="text-center" style={{ textShadow: shadow }}>
          <p className="text-[44px] leading-none text-white" style={{ fontFamily: "Anton, Impact, sans-serif", WebkitTextStroke: `1px ${accent}` }}>5</p>
          <p className="mt-1 text-[15px] uppercase leading-[1.05] text-white" style={{ fontFamily: "Anton, Impact, sans-serif", letterSpacing: "0.02em" }}>{text}</p>
        </div>
      );
    }
  }
}

/** A phone screen showing the template: real footage on its topic with the designed title (like a finished video's opening
 *  frame), and, while hovered, the moving clip with the template's captions, grade and pacing. */
export function TemplatePreview({ t, playing, footage }: { t: VideoTemplate; playing: boolean; footage?: TemplateFootage | null }) {
  const words = (t.example_topic || t.name).split(/\s+/).filter(Boolean);
  const [i, setI] = useState(0);
  const bold = t.caption_style !== "classic";
  const motion = playing && !prefersReducedMotion();
  useEffect(() => {
    if (!motion) return;
    const step = bold ? 380 : 900;
    const id = setInterval(() => setI((n) => (n + 1) % Math.max(1, bold ? words.length : Math.ceil(words.length / 3))), step);
    return () => clearInterval(id);
  }, [motion, bold, words.length]);

  if (t.preview_url) {
    return <video src={t.preview_url} muted loop playsInline autoPlay={playing} className="h-full w-full object-cover" />;
  }
  const accent = t.accent || "#6366f1";
  const capPos = t.caption_position === "top" ? "items-start pt-[16%]" : t.caption_position === "middle" ? "items-center" : "items-end pb-[20%]";
  // The title sits away from the captions: in the lower third when captions run along the top (news ticker), else at the top.
  const titleAtBottom = t.caption_position === "top";
  const caption = bold ? words[i % words.length] : words.slice((i * 3) % words.length, ((i * 3) % words.length) + 3).join(" ");
  return (
    <div className="relative h-full w-full overflow-hidden"
      style={{ filter: `brightness(${1 + t.brightness}) contrast(${t.contrast}) saturate(${t.saturation})` }}>
      <div className={`absolute inset-0 ${motion && t.zoom ? "animate-[tplzoom_6s_ease-in-out_infinite_alternate]" : ""}`}>
        {footage ? (<>
          {footage.poster && <img src={footage.poster} alt="" loading="lazy" className="absolute inset-0 h-full w-full object-cover" />}
          {motion && <video src={footage.video} muted loop autoPlay playsInline preload="auto" className="absolute inset-0 h-full w-full object-cover" />}
        </>) : (
          <div className="absolute inset-0"
            style={{ background: `radial-gradient(120% 80% at 30% 20%, ${accent}cc, transparent 60%), radial-gradient(90% 70% at 80% 90%, ${accent}66, transparent 65%), linear-gradient(160deg, #0f172a, #1e293b 55%, #020617)` }} />
        )}
      </div>
      <div className="absolute inset-0 bg-gradient-to-b from-black/45 via-transparent to-black/50" />
      {!(motion && t.caption_position === "middle") && (
        <div className={`absolute inset-x-0 px-3 ${titleAtBottom ? "bottom-[14%]" : "top-[13%]"} transition-opacity duration-300`}>
          <TemplateTitle t={t} accent={accent} />
        </div>
      )}
      {motion && (
        <div className={`absolute inset-0 flex justify-center px-2 ${capPos}`}>
          <span key={`${i}-${caption}`}
            className={`text-center leading-tight text-white ${bold ? "animate-in zoom-in-75 duration-150 uppercase" : "animate-in fade-in duration-300"}`}
            style={{
              fontFamily: FONT_LOOK[t.caption_font ?? ""] ?? "Inter, sans-serif",
              fontSize: bold ? "1.35rem" : "0.8rem", fontWeight: bold ? 800 : 500,
              textShadow: "0 2px 0 #000, 0 0 6px #000, 2px 0 0 #000, -2px 0 0 #000",
              color: bold ? "#fff" : "#f8fafc",
            }}>
            {caption}
          </span>
        </div>
      )}
      <div className="absolute bottom-1.5 left-1.5 right-1.5 flex items-center gap-1 text-[9px] text-white/85">
        <span className="h-0.5 flex-1 overflow-hidden rounded bg-white/25">
          <span className={`block h-full bg-white/90 ${motion ? "animate-[tplbar_6s_linear_infinite]" : "w-1/3"}`} />
        </span>
        <span className="tabular-nums">0:{t.duration.padStart(2, "0")}</span>
      </div>
      {footage && <span className="absolute bottom-4 right-1.5 text-[8px] text-white/70">Video: {footage.credit} / Pexels</span>}
    </div>
  );
}

type StepKey = "project" | "script" | "voice" | "video";
type StepState = "waiting" | "running" | "done" | "failed";
const STEPS: { key: StepKey; label: string; hint: string }[] = [
  { key: "project", label: "Setting up", hint: "a new project in your History" },
  { key: "script", label: "Writing the script", hint: "in this template's shape, about 10 seconds" },
  { key: "voice", label: "Recording the voice", hint: "with its music, about 20 to 40 seconds" },
  { key: "video", label: "Building the video", hint: "footage, captions, cuts and sounds, about 2 to 3 minutes" },
];

/** Topic in, finished video out: runs Script → Voice → Video Assembly with the template's settings, using the same endpoints the pages use. */
export function MakeFromTemplate({ t, onClose, onStepByStep, footage }: { t: VideoTemplate; onClose: () => void; onStepByStep?: (topic: string) => void; footage?: TemplateFootage | null }) {
  const navigate = useNavigate();
  const [topic, setTopic] = useState(t.example_topic ?? "");
  const [platform, setPlatform] = useState<"youtube" | "facebook">(t.platform === "facebook" ? "facebook" : "youtube");
  const [steps, setSteps] = useState<Record<StepKey, StepState>>({ project: "waiting", script: "waiting", voice: "waiting", video: "waiting" });
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [videoUrl, setVideoUrl] = useState("");
  const [scriptText, setScriptText] = useState("");
  const alive = useRef(true);
  useEffect(() => () => { alive.current = false; }, []);

  const mark = (k: StepKey, s: StepState) => setSteps((prev) => ({ ...prev, [k]: s }));

  const make = async () => {
    if (!topic.trim()) return;
    setRunning(true); setError(""); setVideoUrl("");
    setSteps({ project: "waiting", script: "waiting", voice: "waiting", video: "waiting" });
    let current: StepKey = "project";
    try {
      mark("project", "running");
      const label = platform === "youtube" ? "YouTube Shorts" : "Facebook Reels";
      // The template's settings travel with the project, so "Change a scene" and the other pages open with the same look.
      startNewProject({
        topic: topic.trim(), platform: label, projectPlatform: platform, activePlatform: platform,
        style: t.style, tone: t.tone, duration: t.duration, voiceGender: t.voice_gender, voicePitch: t.voice_pitch,
        voiceSpeed: t.voice_speed, bgMusic: t.bg_music, musicStyle: t.music_style ?? undefined,
        brightness: t.brightness, contrast: t.contrast, saturation: t.saturation, zoom: t.zoom,
        videoLook: templateExtras(t).videoLook,
      });
      const project = await apiFetch<{ id: string }>("/projects", { method: "POST", body: JSON.stringify({ title: topic.trim().slice(0, 120), platform }) });
      updateCurrentProject({ projectId: project.id });
      apiFetch(`/templates/${t.id}/use`, { method: "POST" }).catch(() => { /* a counter only */ });
      mark("project", "done");

      current = "script"; mark("script", "running");
      const script = await apiFetch<{ script: string; hooks: string[] }>("/script/generate", {
        method: "POST",
        body: JSON.stringify({
          topic: topic.trim(), platform, style: t.style, tone: t.tone, duration: t.duration, language: "English",
          user_prompt: t.script_format ?? "", project_id: project.id,
        }),
      });
      const spoken = script.hooks?.[0] ? `${script.hooks[0]}\n\n${script.script}` : script.script;
      setScriptText(spoken);
      mark("script", "done");

      current = "voice"; mark("voice", "running");
      await apiFetchBlob("/voice/generate", {
        method: "POST",
        body: JSON.stringify({
          script: spoken, tone: t.tone, speed: t.voice_speed, gender: t.voice_gender, pitch: t.voice_pitch, format: "mp3",
          bg_music: t.bg_music, music_style: t.music_style ?? "ambient", music_volume: 30, platform, language: "en", project_id: project.id,
        }),
      });
      mark("voice", "done");

      current = "video"; mark("video", "running");
      const job = await apiFetch<{ job_id: string }>("/video/assemble", {
        method: "POST",
        body: JSON.stringify({
          project_id: project.id, platform, brightness: t.brightness, contrast: t.contrast, saturation: t.saturation, zoom: t.zoom,
          caption_style: t.caption_style ?? "bold", caption_position: t.caption_position ?? "bottom", caption_font: t.caption_font,
          transition: t.transition ?? "none", sfx: t.sfx ?? "none", sfx_volume: 60,
        }),
      });
      const started = Date.now();
      for (;;) {
        await new Promise((r) => setTimeout(r, 4000));
        if (!alive.current) return;                         // closed: the render carries on and shows up on the Video page
        const st = await apiFetch<{ status: string }>(`/video/${job.job_id}/status`);
        if (st.status === "complete") break;
        if (st.status === "failed") throw new Error("The video render failed. Open Video Assembly to see why and try again.");
        if (Date.now() - started > 15 * 60 * 1000) throw new Error("The render is taking unusually long. It may still finish: check Video Assembly in a few minutes.");
      }
      const versions = await apiFetch<{ id: string; type: string; stage: string; version_number: number }[]>(`/projects/${project.id}/versions`);
      const latest = versions.filter((a) => a.type === "video" && a.stage === "assembly").sort((a, b) => b.version_number - a.version_number)[0];
      if (latest) setVideoUrl(URL.createObjectURL(await apiFetchBlob(`/projects/${project.id}/versions/${latest.id}/download`)));
      mark("video", "done");
    } catch (e: unknown) {
      mark(current, "failed");
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      if (alive.current) setRunning(false);
    }
  };

  const started = Object.values(steps).some((s) => s !== "waiting");
  const finished = steps.video === "done";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-3" role="dialog" aria-modal="true" aria-label={`Make a video from ${t.name}`}>
      <div className="flex max-h-full w-full max-w-3xl flex-col overflow-hidden rounded-xl border border-border bg-card shadow-2xl">
        <div className="flex items-center gap-2 border-b border-border px-4 py-2.5">
          <Clapperboard size={15} className="text-primary" />
          <h2 className="text-sm font-semibold">{t.name}</h2>
          <PlatformBadge platform={platform} long={false} />
          <button className="ml-auto text-muted-foreground hover:text-foreground" onClick={onClose} aria-label="Close"><X size={16} /></button>
        </div>

        <div className="grid min-h-0 flex-1 grid-cols-1 gap-5 overflow-y-auto p-4 sm:grid-cols-[180px_1fr]">
          <div className="mx-auto aspect-[9/16] w-[180px] overflow-hidden rounded-xl border border-border bg-black">
            {videoUrl ? <video src={videoUrl} controls autoPlay playsInline className="h-full w-full object-cover" /> : <TemplatePreview t={t} playing footage={footage} />}
          </div>

          <div className="flex min-w-0 flex-col gap-3 text-sm">
            {!started && (<>
              <p className="text-muted-foreground">{t.description}</p>
              <label className="block">
                <span className="mb-1 block text-xs font-medium">Your topic</span>
                <input className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
                  value={topic} onChange={(e) => setTopic(e.target.value)} maxLength={150} placeholder={t.example_topic ?? "What is the video about?"} />
              </label>
              <div>
                <span className="mb-1 block text-xs font-medium">Made for</span>
                <div className="flex gap-1.5">
                  {(["youtube", "facebook"] as const).map((p) => (
                    <button key={p} onClick={() => setPlatform(p)}
                      className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${platform === p ? "opt opt-on" : "opt"}`}>
                      {p === "youtube" ? "YouTube Shorts" : "Facebook Reels"}
                    </button>
                  ))}
                </div>
              </div>
              <ul className="grid grid-cols-2 gap-1.5 text-[11px] text-muted-foreground">
                <li className="flex items-center gap-1"><Zap size={11} /> {t.duration} seconds</li>
                <li className="flex items-center gap-1"><Mic size={11} /> {t.voice_gender === "male" ? "Male" : "Female"} voice, {t.tone}</li>
                <li className="flex items-center gap-1"><Music size={11} /> {t.bg_music ? `${t.music_style} music` : "No music"}</li>
                <li className="flex items-center gap-1"><Sparkles size={11} /> {t.sfx && t.sfx !== "none" ? `"${t.sfx}" on every cut` : "Clean cuts"}{t.transition === "crossfade" ? ", dissolves" : ""}</li>
              </ul>
            </>)}

            {started && (
              <ol className="flex flex-col gap-2">
                {STEPS.map((s) => {
                  const st = steps[s.key];
                  return (
                    <li key={s.key} className="flex items-start gap-2">
                      {st === "done" ? <CheckCircle2 size={16} className="mt-0.5 shrink-0 text-emerald-500" />
                        : st === "running" ? <Loader2 size={16} className="mt-0.5 shrink-0 animate-spin text-primary" />
                        : st === "failed" ? <XCircle size={16} className="mt-0.5 shrink-0 text-red-500" />
                        : <Circle size={16} className="mt-0.5 shrink-0 text-muted-foreground/50" />}
                      <span><span className={`font-medium ${st === "waiting" ? "text-muted-foreground" : ""}`}>{s.label}</span>{" "}
                        <span className="text-xs text-muted-foreground">{s.hint}</span></span>
                    </li>
                  );
                })}
              </ol>
            )}
            {running && <p className="text-xs text-muted-foreground">You can close this window: the video keeps rendering and appears in Video Assembly and History.</p>}
            {scriptText && !finished && (
              <details className="rounded-lg border border-border p-2 text-xs"><summary className="cursor-pointer font-medium">Script</summary>
                <p className="mt-1 whitespace-pre-wrap text-muted-foreground">{scriptText}</p></details>
            )}
            {error && <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-2.5 text-xs text-red-400">{error}</div>}

            <div className="mt-auto flex flex-wrap gap-2 pt-1">
              {!finished && (
                <button disabled={running || !topic.trim()} onClick={make}
                  className="flex items-center gap-1.5 rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground hover:brightness-110 disabled:opacity-50">
                  {running ? <Loader2 size={13} className="animate-spin" /> : <Wand2 size={13} />} {error ? "Try again" : running ? "Making your video…" : "Make my video"}
                </button>
              )}
              {!finished && !running && onStepByStep && (
                <button onClick={() => onStepByStep(topic.trim())} title="Same template, but you check the script and the voice before the video is built"
                  className="rounded-lg bg-secondary px-4 py-2 text-xs font-semibold hover:bg-secondary/80">Go step by step</button>
              )}
              {finished && (<>
                <button onClick={() => navigate("/publish")} className="flex items-center gap-1.5 rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground hover:brightness-110">
                  <Play size={13} /> Publish it
                </button>
                <button onClick={() => navigate("/video")} className="rounded-lg bg-secondary px-4 py-2 text-xs font-semibold hover:bg-secondary/80">Change a scene</button>
                <button onClick={() => navigate("/studio")} className="rounded-lg bg-secondary px-4 py-2 text-xs font-semibold hover:bg-secondary/80">Make a thumbnail</button>
              </>)}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
