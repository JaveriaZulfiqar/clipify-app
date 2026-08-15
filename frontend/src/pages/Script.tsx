import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { Sparkles, Zap, FileText, Monitor, Loader2, Copy, Check, Wand2, Gauge } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { saveScriptToHistory } from "@/lib/firebase";
import { useAuth } from "@/context/AuthContext";
import { apiFetch } from "@/lib/apiClient";
import { getCurrentProject, updateCurrentProject, ensureProjectId } from "@/lib/projectStore";

const labelClass  = "text-sm font-medium text-foreground mb-2 block";
const cardClass   = "rounded-xl border border-border bg-card p-6";
const selectClass = "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary";

type Result = { script: string; hooks: string[]; word_count: number; estimated_duration: string };

const Script = () => {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [topic,        setTopic]        = useState("");

  useEffect(() => {
    const project = getCurrentProject();
    if (!project) return;
    if (project.topic) setTopic(project.topic);
    if (project.platform) setPlatform(project.platform === "YouTube Shorts" ? "youtube" : "facebook");
    if (project.tone) {
      const toneMap: Record<string, string> = { "Formal": "formal", "Casual": "casual", "Energetic": "energetic" };
      setTone(toneMap[project.tone] ?? project.tone);
    }
    // Set by Templates.tsx — already lowercase/matching this page's own
    // state values, unlike the tone/platform mapping above which normalizes
    // Input.tsx's capitalized display labels. Consumed once and cleared so a
    // later, unrelated visit to this page doesn't silently reapply a stale
    // template's style/duration.
    if (project.style || project.duration) {
      if (project.style) setStyle(project.style);
      if (project.duration) setDuration(project.duration);
      updateCurrentProject({ style: undefined, duration: undefined });
    }
  }, []);
  const [platform,     setPlatform]     = useState("youtube");
  const [style,        setStyle]        = useState("storytelling");
  const [tone,         setTone]         = useState("casual");
  const [duration,     setDuration]     = useState("60");
  const [loading,        setLoading]        = useState(false);
  const [error,          setError]          = useState("");
  const [result,         setResult]         = useState<null | Result>(null);
  const [selectedHook,   setSelectedHook]   = useState(0);
  const [copied,         setCopied]         = useState(false);
  const [userPrompt,     setUserPrompt]     = useState("");
  const [hookScores,     setHookScores]     = useState<Record<number, number>>({});
  const [scoringHook,    setScoringHook]    = useState<number | null>(null);

  const scoreHook = async (i: number, hook: string) => {
    setScoringHook(i);
    try {
      const res = await apiFetch<{ score: number }>("/analytics/hook-score", {
        method: "POST",
        body: JSON.stringify({ topic, hook }),
      });
      setHookScores((prev) => ({ ...prev, [i]: res.score }));
    } catch {
      // Non-critical — leave unscored rather than surfacing an error banner
    } finally {
      setScoringHook(null);
    }
  };

  const generate = async () => {
    if (!topic.trim()) { setError("Please enter a topic first"); return; }
    setError("");
    setLoading(true);
    try {
      // Reaching Script Engine directly via the sidebar (skipping Content
      // Studio) means no project has been created yet — create one now so
      // this generation gets saved and Voice Studio's Continue button (gated
      // on projectId) isn't silently broken downstream.
      if (!getCurrentProject()?.projectId) {
        try {
          await ensureProjectId(topic, platform === "youtube" ? "YouTube Shorts" : "Facebook Reels");
        } catch { /* non-critical — generation still works without a saved project */ }
      }
      const projectId = getCurrentProject()?.projectId;
      const scriptData = await apiFetch<Result>("/script/generate", {
        method: "POST",
        body: JSON.stringify({
          topic, platform, style, tone, duration, user_prompt: userPrompt, current_script: result?.script ?? "",
          ...(projectId ? { project_id: projectId } : {}),
        }),
      });
      setResult(scriptData);
      setSelectedHook(0);
      if (user) {
        saveScriptToHistory(btoa(user.email), {
          topic,
          script: scriptData.script,
          hooks: scriptData.hooks,
          style,
          platform,
          word_count: scriptData.word_count,
        }).catch(console.error);
      }
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setLoading(false);
    }
  };

  const handleCopy = () => {
    if (!result) return;
    navigator.clipboard.writeText(result.script);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const ToggleBtn = ({ value, current, onChange, children }: {
    value: string; current: string; onChange: (v: string) => void; children: React.ReactNode;
  }) => (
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
                Script Engine
              </h1>
              <p className="text-sm text-muted-foreground mt-1">Generate AI-powered scripts optimized for short-form video</p>
            </div>
            <div className="flex flex-wrap gap-2">
              {[
                { icon: <Sparkles size={13} />, label: "6 Script Styles" },
                { icon: <Zap size={13} />,      label: "Hook Variations"  },
                { icon: <Monitor size={13} />,  label: "Platform Optimized" },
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

          {/* LEFT — Settings */}
          <div className={`${cardClass} border-t-2 border-t-primary/50`}>
            <div className="flex items-center gap-3 mb-5">
              <div className="rounded-lg bg-primary/10 p-2 text-primary"><FileText size={16} /></div>
              <h2 className="text-base font-semibold">Script Settings</h2>
            </div>
            <div className="flex flex-col gap-5">
              <div>
                <label className={labelClass}>Topic</label>
                <textarea
                  rows={4}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary"
                  placeholder="What is your video about? e.g. Top 5 AI tools for students..."
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                />
              </div>
              <div>
                <label className={labelClass}>Script Style</label>
                <select className={selectClass} value={style} onChange={(e) => setStyle(e.target.value)}>
                  <option value="storytelling">Storytelling</option>
                  <option value="listicle">Listicle</option>
                  <option value="news">News</option>
                  <option value="cash-cow">Cash-Cow</option>
                  <option value="educational">Educational</option>
                  <option value="motivational">Motivational</option>
                </select>
              </div>
              <div>
                <label className={labelClass}>Platform</label>
                <div className="flex gap-2">
                  <ToggleBtn value="youtube" current={platform} onChange={setPlatform}>
                    <Monitor size={14} /> YouTube Shorts
                  </ToggleBtn>
                  <ToggleBtn value="facebook" current={platform} onChange={setPlatform}>
                    <Monitor size={14} /> Facebook Reels
                  </ToggleBtn>
                </div>
              </div>
              <div>
                <label className={labelClass}>Tone</label>
                <select className={selectClass} value={tone} onChange={(e) => setTone(e.target.value)}>
                  <option value="casual">Casual</option>
                  <option value="formal">Formal</option>
                  <option value="energetic">Energetic</option>
                </select>
              </div>
              <div>
                <label className={labelClass}>Duration</label>
                <select className={selectClass} value={duration} onChange={(e) => setDuration(e.target.value)}>
                  <option value="30">30s</option>
                  <option value="60">60s</option>
                  <option value="90">90s</option>
                </select>
              </div>
              <div>
                <label className={labelClass}>
                  <span className="flex items-center gap-1.5">
                    <Wand2 size={13} className="text-primary" />
                    {result ? "Enhance Instructions" : "Custom Instructions"}
                    <span className="text-muted-foreground font-normal">(optional)</span>
                  </span>
                </label>
                <textarea
                  rows={3}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary"
                  placeholder={result
                    ? "e.g. Make it funnier, add a CTA at the end, mention a discount code..."
                    : "e.g. Include a joke, start with a question, mention Pakistan..."}
                  value={userPrompt}
                  onChange={(e) => setUserPrompt(e.target.value)}
                />
                {result && (
                  <p className="text-xs text-primary/70 mt-1 flex items-center gap-1">
                    <Wand2 size={10} /> Click Generate to enhance the existing script with your instructions
                  </p>
                )}
              </div>
            </div>
          </div>

          {/* RIGHT — Live Preview */}
          <div className={`${cardClass} border-t-2 border-t-primary/50`}>
            <div className="flex items-center gap-3 mb-5">
              <div className="rounded-lg bg-primary/10 p-2 text-primary"><Sparkles size={16} /></div>
              <h2 className="text-base font-semibold">Live Preview</h2>
            </div>

            {!result ? (
              <div className="flex flex-col items-center justify-center h-64 text-center gap-3">
                <Sparkles size={32} className="text-muted-foreground/40" />
                <p className="text-sm text-muted-foreground">Your script will appear here</p>
              </div>
            ) : (
              <div className="flex flex-col gap-4">
                <div className="relative">
                  <div className="max-h-64 overflow-y-auto rounded-lg border border-border bg-background p-4 text-sm leading-relaxed text-foreground">
                    {result.script}
                  </div>
                  <button
                    onClick={handleCopy}
                    className="absolute top-2 right-2 flex items-center gap-1.5 rounded-md border border-border bg-card px-2 py-1 text-xs text-muted-foreground hover:text-foreground transition-colors"
                  >
                    {copied ? <><Check size={12} /> Copied!</> : <><Copy size={12} /> Copy</>}
                  </button>
                </div>
                <div className="flex gap-2">
                  <span className="rounded-md border border-border bg-secondary px-2 py-1 text-xs text-muted-foreground">{result.word_count} words</span>
                  <span className="rounded-md border border-border bg-secondary px-2 py-1 text-xs text-muted-foreground">~{result.estimated_duration}</span>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Hooks Section */}
        {result && (
          <div className={`${cardClass} mt-6`}>
            <div className="flex items-center gap-3 mb-2">
              <div className="rounded-lg bg-primary/10 p-2 text-primary"><Zap size={16} /></div>
              <h2 className="text-base font-semibold">Choose Your Opening Hook</h2>
            </div>
            <p className="text-xs text-muted-foreground mb-5">Select the hook that best fits your style — it will replace the opening of your script</p>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {result.hooks.map((hook, i) => (
                <div
                  key={i}
                  onClick={() => setSelectedHook(i)}
                  className={`rounded-xl border p-4 cursor-pointer transition-colors ${selectedHook === i ? "border-primary bg-primary/5" : "border-border bg-card hover:border-primary/50"}`}
                >
                  <div className="flex items-center justify-between mb-3">
                    <span className="inline-block rounded-full bg-primary/10 border border-primary/20 px-2 py-0.5 text-xs text-primary">
                      Hook {i + 1}
                    </span>
                    {hookScores[i] !== undefined ? (
                      <span className="flex items-center gap-1 text-xs font-semibold tabular-nums text-primary">
                        <Gauge size={12} /> {Math.round(hookScores[i])}
                      </span>
                    ) : (
                      <button
                        onClick={(e) => { e.stopPropagation(); scoreHook(i, hook); }}
                        disabled={scoringHook === i}
                        className="flex items-center gap-1 text-xs text-muted-foreground hover:text-primary transition-colors"
                      >
                        {scoringHook === i ? <Loader2 size={11} className="animate-spin" /> : <Gauge size={11} />} Score
                      </button>
                    )}
                  </div>
                  <p className="text-sm leading-relaxed text-foreground">{hook}</p>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Generate Button */}
        <div className="mt-6">
          <button
            onClick={generate}
            disabled={loading}
            className="relative w-full overflow-hidden flex items-center justify-center gap-2 rounded-lg bg-primary px-4 py-3 text-sm font-semibold text-primary-foreground shadow-md shadow-primary/30 hover:brightness-110 hover:shadow-primary/50 active:scale-[0.99] transition-all disabled:opacity-50 before:absolute before:inset-0 before:bg-gradient-to-b before:from-white/15 before:to-transparent before:pointer-events-none"
          >
            {loading
              ? <><Loader2 size={14} className="animate-spin" /> {result ? "Enhancing…" : "Generating…"}</>
              : result && userPrompt.trim()
                ? <><Wand2 size={14} /> Enhance Script with AI ✨</>
                : result
                ? <>Regenerate Script ✨</>
                : <><Sparkles size={14} /> Generate Script with AI ✨</>}
          </button>
          <div className="flex flex-wrap justify-center gap-6 mt-3">
            {["✨ Powered by Llama 3.3 70B", "⚡ Generated in seconds", "🎯 Platform optimized"].map((t) => (
              <span key={t} className="text-xs text-muted-foreground">{t}</span>
            ))}
          </div>
        </div>

        {/* Error */}
        {error && (
          <div className="mt-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">{error}</div>
        )}

        {/* Action Row */}
        {result && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-4 rounded-xl border border-border bg-card p-4">
            <button
              onClick={() => {
                updateCurrentProject({ script: result.script, selectedHook: result.hooks[selectedHook] });
                navigate("/voice");
              }}
              className="relative overflow-hidden flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground shadow-md shadow-primary/30 hover:brightness-110 active:scale-95 transition-all before:absolute before:inset-0 before:bg-gradient-to-b before:from-white/15 before:to-transparent before:pointer-events-none"
            >
              Send to Voice Studio →
            </button>
            <span className="text-xs text-muted-foreground">Script ready · {result.word_count} words</span>
            <button
              onClick={generate}
              className="flex items-center gap-2 rounded-lg border border-border bg-card px-4 py-2 text-xs font-medium text-foreground hover:bg-secondary active:scale-95 transition-all"
            >
              Regenerate
            </button>
          </div>
        )}

      </div>
    </DashboardLayout>
  );
};

export default Script;
