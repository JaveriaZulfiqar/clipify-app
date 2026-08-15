import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { Mic, Zap, Download, User, Loader2, FileText, Sliders, Sparkles, CheckCircle2, Music, Film } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { saveVoiceToHistory } from "@/lib/firebase";
import { useAuth } from "@/context/AuthContext";
import { apiFetchBlob } from "@/lib/apiClient";
import { getCurrentProject, updateCurrentProject, ensureProjectId } from "@/lib/projectStore";

const VOICE_NAMES: Record<string, Record<string, string>> = {
  formal:    { male: "Guy",    female: "Aria"     },
  casual:    { male: "Andrew", female: "Jenny"    },
  energetic: { male: "Eric",   female: "Michelle" },
};

const VOICE_DESC: Record<string, string> = {
  Guy:      "Deep, authoritative tone",
  Aria:     "Clear, professional tone",
  Andrew:   "Warm, conversational tone",
  Jenny:    "Friendly, approachable tone",
  Eric:     "Bold, dynamic tone",
  Michelle: "Vibrant, energetic tone",
};

const labelClass = "text-sm font-medium text-foreground mb-2 block";
const cardClass  = "rounded-xl border border-border bg-card p-6";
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
  const [format,      setFormat]      = useState("mp3");
  const [bgMusic,     setBgMusic]     = useState(false);
  const [musicStyle,  setMusicStyle]  = useState("ambient");
  const [musicVolume, setMusicVolume] = useState(30);
  const [audioUrl,    setAudioUrl]    = useState("");
  const [loading,     setLoading]     = useState(false);
  const [error,       setError]       = useState("");

  useEffect(() => {
    const project = getCurrentProject();
    if (project?.script) {
      setScript(project.selectedHook ? project.selectedHook + "\n\n" + project.script : project.script);
      // Consumed by this stage — clear so a later "start new project" isn't
      // polluted by a stale script/hook, while keeping topic/platform/tone
      // around in case the user navigates back.
      updateCurrentProject({ script: undefined, selectedHook: undefined });
    }
    // Set by Templates.tsx — consumed once and cleared the same way, so a
    // later unrelated visit doesn't silently reapply a stale template's
    // voice settings.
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

  const voiceName = VOICE_NAMES[tone]?.[gender] ?? "Jenny";
  const wordCount = script.trim().split(/\s+/).filter(Boolean).length;

  const handleGenerate = async () => {
    if (!script.trim()) { setError("Please enter a script first"); return; }
    setError("");
    setLoading(true);
    try {
      // Same reasoning as Script.tsx — reaching Voice Studio directly via the
      // sidebar (pasting a script rather than flowing in from Script Engine)
      // shouldn't leave the project unset either, or the Continue button below
      // never appears.
      if (!getCurrentProject()?.projectId) {
        try { await ensureProjectId(script.slice(0, 80)); } catch { /* non-critical */ }
      }
      const projectId = getCurrentProject()?.projectId;
      const blob = await apiFetchBlob("/voice/generate", {
        method: "POST",
        body: JSON.stringify({
          script, tone, speed, gender, format, pitch,
          bg_music: bgMusic, music_style: musicStyle, music_volume: musicVolume,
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
      <div className="mx-auto max-w-7xl px-6 py-8">

        {/* Header */}
        <div className="relative overflow-hidden mb-8">
          <div className="absolute -top-4 -left-4 w-24 h-24 bg-primary/20 rounded-full blur-2xl" />
          <div className="relative flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h1 className="text-3xl font-bold bg-gradient-to-r from-primary to-emerald-300 bg-clip-text text-transparent">
                Voice Studio
              </h1>
              <p className="text-sm text-muted-foreground mt-1">Transform your script into a professional AI voiceover</p>
            </div>
            <div className="flex flex-wrap gap-2">
              {[
                { icon: <Mic size={13} />, label: "17 AI Voices" },
                { icon: <Zap size={13} />, label: "4 Speed Options" },
                { icon: <Download size={13} />, label: "MP3 & WAV Export" },
              ].map(({ icon, label }) => (
                <span key={label} className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-3 py-1 text-xs text-muted-foreground hover:border-primary/50 hover:text-primary transition-colors cursor-default">
                  {icon}{label}
                </span>
              ))}
            </div>
          </div>
        </div>

        {/* Two-column layout */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">

          {/* LEFT — Script */}
          <div className={`${cardClass} border-t-2 border-t-primary/50`}>
            <div className="flex items-center gap-3 mb-4">
              <div className="rounded-lg bg-primary/10 p-2 text-primary"><FileText size={16} /></div>
              <h2 className="text-base font-semibold text-foreground">Your Script</h2>
            </div>
            <textarea
              rows={8}
              className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary"
              placeholder="Paste your script here..."
              value={script}
              onChange={(e) => setScript(e.target.value)}
            />
            <div className="flex justify-between mt-1">
              <span className="text-xs text-muted-foreground">{wordCount} words</span>
              <span className="text-xs text-muted-foreground">{script.length} characters</span>
            </div>
            <p className="text-xs text-muted-foreground/70 mt-2 italic">
              💡 Tip: Shorter scripts (under 150 words) produce the best voiceovers
            </p>
          </div>

          {/* RIGHT — Voice Configuration */}
          <div className={`${cardClass} border-t-2 border-t-primary/50 bg-gradient-to-br from-card to-secondary`}>
            <div className="flex items-center gap-3 mb-4">
              <div className="rounded-lg bg-primary/10 p-2 text-primary"><Sliders size={16} /></div>
              <h2 className="text-base font-semibold text-foreground">Voice Configuration</h2>
            </div>
            <div className="flex flex-col gap-5">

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

              <div>
                <label className={labelClass}>Export Format</label>
                <div className="flex gap-2">
                  <ToggleBtn value="mp3" current={format} onChange={setFormat}>MP3</ToggleBtn>
                  <ToggleBtn value="wav" current={format} onChange={setFormat}>WAV</ToggleBtn>
                </div>
              </div>

              <div>
                <label className={labelClass}>Selected Voice</label>
                <div className="rounded-lg border border-primary/30 bg-primary/5 px-4 py-3">
                  <div className="flex items-center gap-2">
                    <span className="w-2 h-2 rounded-full bg-primary animate-pulse" />
                    <span className="text-sm text-primary font-medium">{voiceName}</span>
                  </div>
                  <p className="text-xs text-muted-foreground mt-1">{VOICE_DESC[voiceName]}</p>
                </div>
              </div>

            </div>
          </div>
        </div>

        {/* Background Music Card */}
        <div className={`${cardClass} mt-6`}>
          <div className="flex items-center gap-3 mb-4">
            <div className="rounded-lg bg-primary/10 p-2 text-primary"><Music size={16} /></div>
            <h2 className="text-base font-semibold text-foreground">Background Music</h2>
            <span className="rounded-full bg-secondary text-muted-foreground text-xs px-2 py-0.5 ml-2">Optional</span>
          </div>

          {/* Toggle row */}
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-foreground">Enable Background Music</span>
            <button
              onClick={() => setBgMusic(!bgMusic)}
              className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors cursor-pointer ${bgMusic ? "bg-primary" : "bg-secondary"}`}
            >
              <span className={`inline-block h-4 w-4 rounded-full bg-white transform transition-transform ${bgMusic ? "translate-x-6" : "translate-x-1"}`} />
            </button>
          </div>

          {/* Expanded controls */}
          {bgMusic && (
            <div className="mt-5 flex flex-col gap-5">
              <div>
                <label className={labelClass}>Music Style</label>
                <select className={selectClass} value={musicStyle} onChange={(e) => setMusicStyle(e.target.value)}>
                  <option value="ambient">Ambient</option>
                  <option value="upbeat">Upbeat</option>
                  <option value="cinematic">Cinematic</option>
                  <option value="lofi">Lo-Fi</option>
                </select>
              </div>

              <div>
                <div className="flex justify-between mb-2">
                  <span className="text-sm font-medium text-foreground">Music Volume</span>
                  <span className="text-sm font-medium text-primary">{musicVolume}%</span>
                </div>
                <input
                  type="range"
                  min="0"
                  max="100"
                  value={musicVolume}
                  onChange={(e) => setMusicVolume(Number(e.target.value))}
                  className="w-full h-2 rounded-lg appearance-none cursor-pointer accent-primary"
                />
                <p className="text-xs text-muted-foreground mt-1">
                  Voiceover will always be louder than background music
                </p>
              </div>

              <div className="rounded-lg border border-primary/20 bg-primary/5 px-3 py-2 text-xs text-primary mt-1">
                🎵 {musicStyle.charAt(0).toUpperCase() + musicStyle.slice(1)} music will be mixed at {musicVolume}% volume
              </div>
            </div>
          )}
        </div>

        {/* Generate Button */}
        <div className="mt-6">
          <button
            onClick={handleGenerate}
            disabled={loading}
            className="relative w-full overflow-hidden flex items-center justify-center gap-2 rounded-lg bg-primary px-4 py-3 text-sm font-semibold text-primary-foreground shadow-md shadow-primary/30 hover:brightness-110 hover:shadow-primary/50 active:scale-[0.99] transition-all disabled:opacity-50 before:absolute before:inset-0 before:bg-gradient-to-b before:from-white/15 before:to-transparent before:pointer-events-none"
          >
            {loading ? (
              <><Loader2 size={14} className="animate-spin" /> Generating voiceover…</>
            ) : (
              <><Mic size={14} /> Generate Professional Voiceover <Sparkles size={14} /></>
            )}
          </button>
          <div className="flex flex-wrap justify-center gap-6 mt-3">
            {["🎙️ Microsoft Neural Voices", "⚡ Generated in seconds", "🎵 Studio quality audio"].map((t) => (
              <span key={t} className="text-xs text-muted-foreground">{t}</span>
            ))}
          </div>
        </div>

        {/* Error */}
        {error && (
          <div className="mt-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">
            {error}
          </div>
        )}

        {/* Audio Player */}
        {audioUrl && (
          <div className={`${cardClass} mt-6 border-t-2 border-t-primary overflow-hidden`}>
            <div className="bg-primary/10 border-b border-primary/20 px-6 py-3 -mx-6 -mt-6 mb-4 rounded-t-xl flex items-center gap-2">
              <CheckCircle2 size={16} className="text-primary" />
              <span className="text-sm font-medium text-primary">Your voiceover is ready!</span>
            </div>

            <div className="flex items-center gap-4 mb-4">
              <div className="w-12 h-12 rounded-full bg-primary/20 flex items-center justify-center text-primary shrink-0">
                <Mic size={20} />
              </div>
              <div>
                <p className="text-sm font-semibold text-foreground">{voiceName}</p>
                <p className="text-xs text-muted-foreground">
                  {tone} · {speed}x · {pitch} · {format.toUpperCase()}
                  {bgMusic ? ` · 🎵 ${musicStyle} ${musicVolume}%` : ""}
                </p>
              </div>
            </div>

            <audio controls className="w-full mt-1" src={audioUrl} />

            <div className="flex gap-3 mt-4">
              <button
                onClick={() => handleDownload("mp3")}
                className={format === "mp3"
                  ? "relative overflow-hidden flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground shadow-md shadow-primary/30 hover:brightness-110 active:scale-95 transition-all before:absolute before:inset-0 before:bg-gradient-to-b before:from-white/15 before:to-transparent before:pointer-events-none"
                  : "flex items-center gap-2 rounded-lg border border-border bg-card px-4 py-2 text-xs text-foreground hover:bg-secondary active:scale-95 transition-all"}
              >
                <Download size={13} /> Download MP3
              </button>
              <button
                onClick={() => handleDownload("wav")}
                className={format === "wav"
                  ? "relative overflow-hidden flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground shadow-md shadow-primary/30 hover:brightness-110 active:scale-95 transition-all before:absolute before:inset-0 before:bg-gradient-to-b before:from-white/15 before:to-transparent before:pointer-events-none"
                  : "flex items-center gap-2 rounded-lg border border-border bg-card px-4 py-2 text-xs text-foreground hover:bg-secondary active:scale-95 transition-all"}
              >
                <Download size={13} /> Download WAV
              </button>
            </div>

            {getCurrentProject()?.projectId && (
              <div className="mt-4 pt-4 border-t border-border flex items-center justify-between gap-4">
                <span className="text-xs text-muted-foreground">Voiceover saved to this project</span>
                <button
                  onClick={() => navigate("/video")}
                  className="relative overflow-hidden flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground shadow-md shadow-primary/30 hover:brightness-110 active:scale-95 transition-all before:absolute before:inset-0 before:bg-gradient-to-b before:from-white/15 before:to-transparent before:pointer-events-none"
                >
                  <Film size={13} /> Continue to Video Assembly →
                </button>
              </div>
            )}
          </div>
        )}

      </div>
    </DashboardLayout>
  );
};

export default Voice;
