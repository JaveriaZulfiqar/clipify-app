import { useState, useEffect, useRef, useMemo } from "react";
import { loadPreferences, splitVoice } from "@/lib/preferences";
import { useNavigate, Link } from "react-router-dom";
import { Mic, Download, User, Loader2, FileText, Sliders, Sparkles, CheckCircle2, Music, Film, Globe } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { PageHeader } from "@/components/PageHeader";
import { PipelineStepper } from "@/components/PipelineStepper";
import { saveVoiceToHistory } from "@/lib/firebase";
import { useAuth } from "@/context/AuthContext";
import { apiFetch, apiFetchBlob } from "@/lib/apiClient";
import { getCurrentProject, updateCurrentProject, ensureProjectId } from "@/lib/projectStore";
import { PlatformToggle } from "@/components/PlatformToggle";
import { languageLabel } from "@/lib/languages";

interface PipelineStageState {
  latest: { id: string; artifact_metadata: Record<string, unknown> | null } | null;
}
interface PipelineStateResponse {
  stages: { script?: PipelineStageState; voice?: PipelineStageState };
}

const VOICE_NAMES: Record<string, Record<string, string>> = {
  formal:    { male: "Guy",    female: "Aria"     },
  casual:    { male: "Andrew", female: "Ava"      },
  energetic: { male: "Eric",   female: "Michelle" },
};

const VOICE_DESC: Record<string, string> = {
  Guy:      "Deep, authoritative tone",
  Aria:     "Clear, professional tone",
  Andrew:   "Warm, conversational tone",
  Ava:      "Friendly, natural, conversational tone",
  Jenny:    "Friendly, approachable tone",
  Eric:     "Bold, dynamic tone",
  Michelle: "Vibrant, energetic tone",
};

const labelClass = "text-sm font-medium text-foreground mb-2 block";
const cardClass  = "rounded-xl border border-border bg-card p-5";
const selectClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary";

const Voice = () => {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [script,      setScript]      = useState("");
  const [tone,        setTone]        = useState("casual");
  const [gender,      setGender]      = useState("female");
  const [speed,       setSpeed]       = useState("1");
  const [pitch,       setPitch]       = useState("normal");
  const [engine,      setEngine]      = useState("edge");
  const [format,      setFormat]      = useState("mp3");
  const [bgMusic,     setBgMusic]     = useState(false);
  const [musicStyle,  setMusicStyle]  = useState("ambient");
  const [musicOptions, setMusicOptions] = useState<{ key: string; label: string; hint: string }[]>([
    { key: "ambient", label: "Ambient", hint: "" }, { key: "upbeat", label: "Upbeat", hint: "" },
    { key: "cinematic", label: "Cinematic", hint: "" }, { key: "lofi", label: "Lo-Fi", hint: "" },
  ]);
  const [previewing, setPreviewing] = useState(false);
  const previewRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    apiFetch<{ key: string; label: string; hint: string }[]>("/voice/music-styles")
      .then((list) => { if (list.length) setMusicOptions(list); })
      .catch(() => { /* keep the built-in list */ });
  }, []);

  const togglePreview = async () => {
    if (previewing) { previewRef.current?.pause(); setPreviewing(false); return; }
    try {
      const blob = await apiFetchBlob(`/voice/music-preview/${musicStyle}`);
      previewRef.current?.pause();
      const audio = new Audio(URL.createObjectURL(blob));
      audio.volume = 0.6;
      audio.onended = () => setPreviewing(false);
      previewRef.current = audio;
      await audio.play();
      setPreviewing(true);
    } catch { setPreviewing(false); }
  };
  const [musicVolume, setMusicVolume] = useState(30);
  const [audioUrl,    setAudioUrl]    = useState("");
  const [loading,     setLoading]     = useState(false);
  const [error,       setError]       = useState("");
  const [restoring,   setRestoring]   = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const isDual = getCurrentProject()?.projectPlatform === "both";
  // Resolved synchronously, same reasoning as Script.tsx — the restore
  // effect below fires on this same first render and needs the right
  // platform immediately.
  const [platform, setPlatform] = useState<string>(() => getCurrentProject()?.activePlatform ?? "youtube");

  const changePlatform = (p: string) => {
    setPlatform(p);
    updateCurrentProject({ activePlatform: p as "youtube" | "facebook" });
    // Clears this platform's stale script/audio so the restore effect below
    // re-fetches the other platform's saved version instead of showing this
    // one's leftovers.
    setScript("");
    setAudioUrl("");
  };

  // True when the script was handed over from Script Engine (with the chosen
  // hook in front). The restore effect below must not replace it with the
  // saved, hook-less version of the script.
  const handedOverRef = useRef(false);

  // The saved default voice (tone and gender) is the starting choice, unless a template already chose voice settings for this project.
  const startProject = useMemo(() => getCurrentProject(), []);
  useEffect(() => {
    const fromTemplate = startProject?.voiceGender || startProject?.voicePitch || startProject?.voiceSpeed || startProject?.bgMusic !== undefined || startProject?.musicStyle;
    if (fromTemplate) return;
    loadPreferences().then((p) => { const v = splitVoice(p?.default_voice); if (v) { setTone(v.tone); setGender(v.gender); } });
  }, [startProject]);

  useEffect(() => {
    const project = getCurrentProject();
    if (project?.script) {
      handedOverRef.current = true;
      setScript(project.selectedHook ? project.selectedHook + "\n\n" + project.script : project.script);
      updateCurrentProject({ script: undefined, selectedHook: undefined });
    }
    if (project?.voiceGender || project?.voicePitch || project?.voiceSpeed || project?.bgMusic !== undefined || project?.musicStyle) {
      if (project.tone) setTone(project.tone);
      if (project.voiceGender) setGender(project.voiceGender);
      if (project.voicePitch) setPitch(project.voicePitch);
      if (project.voiceSpeed) setSpeed(project.voiceSpeed);
      if (project.bgMusic !== undefined) setBgMusic(project.bgMusic);
      if (project.musicStyle) setMusicStyle(project.musicStyle);
      updateCurrentProject({
        voiceGender: undefined, voicePitch: undefined, voiceSpeed: undefined,
        bgMusic: undefined, musicStyle: undefined,
      });
    }
  }, []);

  // Same problem Script Engine has: a previously generated voiceover only
  // lived in local `audioUrl` state, so navigating away (e.g. to reconnect
  // an account) and back showed a blank page even though the audio was
  // safely saved. Restore both the script text it was generated from and
  // the finished audio from the backend when neither is already present.
  useEffect(() => {
    const projectId = getCurrentProject()?.projectId;
    if (!projectId) return;
    setRestoring(true);
    const query = isDual ? `?platform=${platform}` : "";
    apiFetch<PipelineStateResponse>(`/pipeline/by-project/${projectId}${query}`)
      .then(async (pipe) => {
        const scriptLatest = pipe.stages.script?.latest;
        if (scriptLatest && !script && !handedOverRef.current) {
          try {
            const blob = await apiFetchBlob(`/projects/${projectId}/versions/${scriptLatest.id}/download`);
            setScript(await blob.text());
          } catch { /* non-critical — versions page still has the raw download */ }
        }
        const voiceLatest = pipe.stages.voice?.latest;
        if (voiceLatest && !audioUrl) {
          const meta = (voiceLatest.artifact_metadata ?? {}) as Record<string, string>;
          if (meta.tone) setTone(meta.tone);
          if (meta.gender) setGender(meta.gender);
          if (meta.speed) setSpeed(meta.speed);
          if (meta.pitch) setPitch(meta.pitch);
          if (meta.format) setFormat(meta.format);
          try {
            const blob = await apiFetchBlob(`/projects/${projectId}/versions/${voiceLatest.id}/download`);
            setAudioUrl(URL.createObjectURL(blob));
          } catch { /* non-critical — Generate is still right there */ }
        }
      })
      .catch(() => { /* no saved pipeline state yet for this project — fine, fresh form */ })
      .finally(() => setRestoring(false));
    // Re-runs when the platform toggle changes (changePlatform clears
    // script/audioUrl first) — otherwise only once per mount, same as before.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [platform]);

  // Auto-grows with the script's length instead of a fixed box that either
  // clips a long script or leaves a lot of empty space for a short one.
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight}px`;
  }, [script]);

  const dubbingLanguage = getCurrentProject()?.language ?? "en";
  // The tone-based English names (Jenny, Guy, ...) don't exist for other
  // languages — showing "Jenny" while actually dubbing in Spanish was
  // flat-out misleading about which voice would actually be used.
  const voiceName = dubbingLanguage === "en" ? (engine === "kokoro" && gender === "female" ? "Kokoro (Heart)" : (VOICE_NAMES[tone]?.[gender] ?? "Ava")) : `${languageLabel(dubbingLanguage)} voice`;
  const voiceDesc = dubbingLanguage === "en" ? (voiceName === "Kokoro (Heart)" ? "Open-source natural voice (beta)" : VOICE_DESC[voiceName]) : `${gender === "male" ? "Male" : "Female"} ${languageLabel(dubbingLanguage)} narration`;
  const wordCount = script.trim().split(/\s+/).filter(Boolean).length;

  const handleGenerate = async () => {
    if (!script.trim()) { setError("Please enter a script first"); return; }
    setError("");
    setLoading(true);
    try {
      if (!getCurrentProject()?.projectId) {
        try { await ensureProjectId(script.slice(0, 80)); } catch { /* non-critical */ }
      }
      const projectId = getCurrentProject()?.projectId;
      const blob = await apiFetchBlob("/voice/generate", {
        method: "POST",
        body: JSON.stringify({
          script, tone, speed, gender, format, pitch, engine,
          bg_music: bgMusic, music_style: musicStyle, music_volume: musicVolume,
          platform, language: getCurrentProject()?.language ?? "en",
          ...(projectId ? { project_id: projectId } : {}),
        }),
      });
      setAudioUrl(URL.createObjectURL(blob));
      if (user) {
        saveVoiceToHistory(btoa(user.email), {
          script, tone, gender, speed, pitch, format,
        }).catch(console.error);
      }
    } catch {
      setError("Failed to generate voiceover. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  const handleDownload = (ext: string) => {
    const a = document.createElement("a");
    a.href = audioUrl;
    a.download = `clipify-voiceover.${ext}`;
    a.click();
  };

  const ToggleBtn = ({
    value, current, onChange, children,
  }: { value: string; current: string; onChange: (v: string) => void; children: React.ReactNode }) => (
    <button
      onClick={() => onChange(value)}
      className={`flex-1 flex items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors
        ${current === value ? "bg-primary text-primary-foreground" : "bg-secondary text-foreground hover:bg-secondary/80"}`}
    >
      {children}
    </button>
  );

  return (
    <DashboardLayout>
      <div className="flex h-full flex-col">
        <PageHeader
          icon={Mic}
          title="Voice Studio"
          subtitle="Transform your script into a professional AI voiceover"
          stepper={<PipelineStepper current="voice" />}
          actions={
            <>
              {isDual && <PlatformToggle value={platform as "youtube" | "facebook"} onChange={changePlatform} />}
              <button
                onClick={handleGenerate}
                disabled={loading}
                className="relative overflow-hidden flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground shadow-md shadow-primary/30 hover:brightness-110 active:scale-95 transition-all disabled:opacity-50"
              >
                {loading ? <><Loader2 size={13} className="animate-spin" /> Generating…</> : <><Mic size={13} /> Generate Voiceover</>}
              </button>
            </>
          }
        />

        <div className="flex-1 overflow-y-auto px-6 py-5 animate-in fade-in slide-in-from-bottom-1 duration-300">
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">

            {/* LEFT — Script (spans 2 cols) */}
            <div className={`${cardClass} border-t-2 border-t-primary/50 lg:col-span-2`}>
              <div className="flex items-center gap-3 mb-3">
                <div className="rounded-lg bg-primary/10 p-2 text-primary"><FileText size={16} /></div>
                <h2 className="text-sm font-semibold text-foreground">Your Script</h2>
                {restoring && <Loader2 size={13} className="animate-spin text-muted-foreground ml-auto" />}
              </div>
              <textarea
                ref={textareaRef}
                className="w-full min-h-[9rem] resize-none overflow-hidden rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary"
                placeholder="Paste your script here..."
                value={script}
                onChange={(e) => setScript(e.target.value)}
              />
              <div className="flex justify-between mt-1">
                <span className="text-xs text-muted-foreground">{wordCount} words</span>
                <span className="text-xs text-muted-foreground">{script.length} characters</span>
              </div>
              <p className="text-xs text-muted-foreground/70 mt-2 italic">
                Tip: shorter scripts (under 150 words) produce the best voiceovers
              </p>

              {/* Background Music — folded into this column so the page doesn't need a third full-width row */}
              <div className="mt-4 pt-4 border-t border-border">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Music size={14} className="text-primary" />
                    <span className="text-sm font-medium text-foreground">Background Music</span>
                  </div>
                  <button
                    onClick={() => setBgMusic(!bgMusic)}
                    className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors cursor-pointer ${bgMusic ? "bg-primary" : "bg-secondary"}`}
                  >
                    <span className={`inline-block h-4 w-4 rounded-full bg-white transform transition-transform ${bgMusic ? "translate-x-6" : "translate-x-1"}`} />
                  </button>
                </div>
                {bgMusic && (
                  <div className="mt-3 grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                      <label className={labelClass}>Music Style</label>
                      <div className="flex gap-2">
                        <select
                          className={selectClass}
                          value={musicStyle}
                          onChange={(e) => { previewRef.current?.pause(); setPreviewing(false); setMusicStyle(e.target.value); }}
                        >
                          {musicOptions.map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}
                        </select>
                        <button
                          type="button"
                          onClick={togglePreview}
                          className="shrink-0 rounded-lg bg-secondary px-3 text-xs font-medium text-foreground hover:bg-secondary/80"
                        >
                          {previewing ? "Stop" : "Preview"}
                        </button>
                      </div>
                      <p className="mt-1.5 text-xs text-muted-foreground">
                        {musicOptions.find((m) => m.key === musicStyle)?.hint}
                        {" "}Original music made for Clipify — no copyright claims.
                      </p>
                    </div>
                    <div>
                      <div className="flex justify-between mb-2">
                        <span className="text-sm font-medium text-foreground">Volume</span>
                        <span className="text-sm font-medium text-primary">{musicVolume}%</span>
                      </div>
                      <input
                        type="range" min="0" max="100" value={musicVolume}
                        onChange={(e) => setMusicVolume(Number(e.target.value))}
                        className="w-full h-2 rounded-lg appearance-none cursor-pointer accent-primary mt-2.5"
                      />
                    </div>
                  </div>
                )}
              </div>
            </div>

            {/* RIGHT — Voice Configuration */}
            <div className={`${cardClass} border-t-2 border-t-primary/50 bg-gradient-to-br from-card to-secondary`}>
              <div className="flex items-center gap-3 mb-3">
                <div className="rounded-lg bg-primary/10 p-2 text-primary"><Sliders size={16} /></div>
                <h2 className="text-sm font-semibold text-foreground">Voice Configuration</h2>
              </div>
              <div className="flex flex-col gap-4">
                {(getCurrentProject()?.language ?? "en") !== "en" && (
                  <div className="flex items-center gap-2 rounded-lg border border-primary/30 bg-primary/5 px-3 py-2 text-xs text-foreground">
                    <Globe size={13} className="text-primary shrink-0" />
                    Dubbing in <strong>{languageLabel(getCurrentProject()?.language ?? "en")}</strong> — tone preset below is ignored for non-English voices, gender still applies.
                    <Link to="/script" className="ml-auto text-primary hover:underline shrink-0">Change</Link>
                  </div>
                )}
                <div>
                  <label className={labelClass}>Tone Preset</label>
                  <select className={selectClass} value={tone} onChange={(e) => setTone(e.target.value)}>
                    <option value="formal">Formal</option>
                    <option value="casual">Casual</option>
                    <option value="energetic">Energetic</option>
                  </select>
                </div>
                <div>
                  <label className={labelClass}>Voice Gender</label>
                  <div className="flex gap-2">
                    <ToggleBtn value="male" current={gender} onChange={setGender}><User size={14} /> Male</ToggleBtn>
                    <ToggleBtn value="female" current={gender} onChange={setGender}><User size={14} /> Female</ToggleBtn>
                  </div>
                </div>
                {dubbingLanguage === "en" && gender === "female" && (
                  <div>
                    <label className={labelClass}>Voice engine</label>
                    <select className={selectClass} value={engine} onChange={(e) => setEngine(e.target.value)}>
                      <option value="edge">Standard (Microsoft)</option>
                      <option value="kokoro">Natural (Kokoro, beta, slower)</option>
                    </select>
                    {engine === "kokoro" && (
                      <p className="mt-1 text-xs text-muted-foreground">
                        Open-source voice rated more natural in our listening test (one listener). Takes about 1.5x the audio length to
                        generate. Pitch is ignored. Falls back to Standard if unavailable.
                      </p>
                    )}
                  </div>
                )}
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className={labelClass}>Speed</label>
                    <select className={selectClass} value={speed} onChange={(e) => setSpeed(e.target.value)}>
                      <option value="0.75">0.75x</option>
                      <option value="1">1x</option>
                      <option value="1.25">1.25x</option>
                      <option value="1.5">1.5x</option>
                    </select>
                  </div>
                  <div>
                    <label className={labelClass}>Pitch</label>
                    <select className={selectClass} value={pitch} onChange={(e) => setPitch(e.target.value)}>
                      <option value="high">High</option>
                      <option value="normal">Normal</option>
                      <option value="low">Low</option>
                    </select>
                  </div>
                </div>
                <div>
                  <label className={labelClass}>Export Format</label>
                  <div className="flex gap-2">
                    <ToggleBtn value="mp3" current={format} onChange={setFormat}>MP3</ToggleBtn>
                    <ToggleBtn value="wav" current={format} onChange={setFormat}>WAV</ToggleBtn>
                  </div>
                </div>
                <div>
                  <label className={labelClass}>Selected Voice</label>
                  <div className="rounded-lg border border-primary/30 bg-primary/5 px-4 py-2.5">
                    <div className="flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-primary animate-pulse" />
                      <span className="text-sm text-primary font-medium">{voiceName}</span>
                    </div>
                    <p className="text-xs text-muted-foreground mt-1">{voiceDesc}</p>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {error && (
            <div className="mt-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">
              {error}
            </div>
          )}

          {audioUrl && (
            <div className={`${cardClass} mt-4 border-t-2 border-t-primary overflow-hidden`}>
              <div className="bg-primary/10 border-b border-primary/20 px-5 py-2.5 -mx-5 -mt-5 mb-4 rounded-t-xl flex items-center gap-2">
                <CheckCircle2 size={16} className="text-primary" />
                <span className="text-sm font-medium text-primary">Your voiceover is ready!</span>
              </div>

              <div className="flex items-center gap-4 mb-3">
                <div className="w-11 h-11 rounded-full bg-primary/20 flex items-center justify-center text-primary shrink-0">
                  <Mic size={18} />
                </div>
                <div>
                  <p className="text-sm font-semibold text-foreground">{voiceName}</p>
                  <p className="text-xs text-muted-foreground">
                    {tone} · {speed}x · {pitch} · {format.toUpperCase()}
                    {bgMusic ? ` · ${musicStyle} ${musicVolume}%` : ""}
                  </p>
                </div>
              </div>

              <audio controls className="w-full mt-1" src={audioUrl} />

              <div className="flex flex-wrap items-center gap-3 mt-4">
                <button
                  onClick={() => handleDownload(format)}
                  className="relative overflow-hidden flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground shadow-md shadow-primary/30 hover:brightness-110 active:scale-95 transition-all"
                >
                  <Download size={13} /> Download {format.toUpperCase()}
                </button>
                {getCurrentProject()?.projectId && (
                  <button
                    onClick={() => navigate("/video")}
                    className="ml-auto relative overflow-hidden flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground shadow-md shadow-primary/30 hover:brightness-110 active:scale-95 transition-all"
                  >
                    <Film size={13} /> Continue to Video Assembly →
                  </button>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </DashboardLayout>
  );
};

export default Voice;
