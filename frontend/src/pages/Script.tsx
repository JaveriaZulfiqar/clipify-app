import { useState, useEffect, useMemo } from "react";
import { loadPreferences, languageCodeFromLabel, resetPreferencesCache } from "@/lib/preferences";
import { useNavigate } from "react-router-dom";
import { Sparkles, Zap, FileText, Monitor, Loader2, Copy, Check, Wand2, Gauge, RefreshCw } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { PageHeader } from "@/components/PageHeader";
import { PreviousVideos } from "@/components/PreviousVideos";
import { PipelineStepper } from "@/components/PipelineStepper";
import { saveScriptToHistory } from "@/lib/firebase";
import { useAuth } from "@/context/AuthContext";
import { apiFetch } from "@/lib/apiClient";
import { getCurrentProject, updateCurrentProject, ensureProjectId } from "@/lib/projectStore";
import { PlatformToggle } from "@/components/PlatformToggle";
import { apiFetchBlob } from "@/lib/apiClient";
import { LANGUAGES, languageLabel } from "@/lib/languages";

const WORDS_PER_SECOND = 2.5;
function estimatedDurationLabel(wordCount: number): string {
  const totalSeconds = Math.round(wordCount / WORDS_PER_SECOND);
  return `${Math.floor(totalSeconds / 60)}m ${totalSeconds % 60}s`;
}

interface PipelineStageState {
  latest: { id: string; artifact_metadata: { hooks?: string[]; word_count?: number } | null } | null;
}
interface PipelineStateResponse {
  stages: { script?: PipelineStageState };
}

const labelClass  = "text-sm font-medium text-foreground mb-2 block";
const cardClass   = "rounded-xl border border-border bg-card p-5";
const selectClass = "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary";

type Result = { script: string; hooks: string[]; word_count: number; estimated_duration: string; safety_notice?: string; fact_check?: string[]; platform_note?: string };

const Script = () => {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [topic,        setTopic]        = useState("");
  const isDual = getCurrentProject()?.projectPlatform === "both";
  // Resolved synchronously at first render (not in an effect) — the restore
  // effect below fires on this same first render and needs the *right*
  // platform immediately, not one render later, or it would restore whichever
  // platform's script happened to be default and then get stuck since that
  // effect no-ops once `result` is set.
  const [platform, setPlatform] = useState<string>(() => {
    const project = getCurrentProject();
    if (project?.projectPlatform === "both" && project?.activePlatform) return project.activePlatform;
    if (project?.platform) return project.platform === "YouTube Shorts" ? "youtube" : "facebook";
    return "youtube";
  });

  const changePlatform = (p: string) => {
    setPlatform(p);
    updateCurrentProject({ activePlatform: p as "youtube" | "facebook" });
    setResult(null); // clears the other platform's preview so the restore effect below re-fetches this one's
  };

  // Saved preferences are the starting style and language, unless a template or an earlier choice in this project already set them.
  const startProject = useMemo(() => getCurrentProject(), []);
  useEffect(() => {
    loadPreferences().then((p) => {
      if (!p) return;
      if (!startProject?.style && p.default_style) setStyle(p.default_style);
      if (!startProject?.language) { const code = languageCodeFromLabel(p.language); if (code) setLanguage(code); }
    });
  }, [startProject]);

  useEffect(() => {
    const project = getCurrentProject();
    if (!project) return;
    if (project.topic) setTopic(project.topic);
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
  const [style,        setStyle]        = useState("storytelling");
  const [tone,         setTone]         = useState("casual");
  const [duration,     setDuration]     = useState("60");
  const [language,     setLanguage]     = useState(() => getCurrentProject()?.language ?? "en");
  const [loading,        setLoading]        = useState(false);
  const [error,          setError]          = useState("");
  const [result,         setResult]         = useState<null | Result>(null);
  const [selectedHook,   setSelectedHook]   = useState(0);
  const [styleRefs,      setStyleRefs]      = useState<string[]>(() => getCurrentProject()?.referenceIds ?? []);
  const [styleStrength,  setStyleStrength]  = useState<"light" | "balanced" | "strong">("balanced");
  const [copied,         setCopied]         = useState(false);
  // Viewer requests carried over by "Make this next" start here; the person can edit or clear them.
  const [userPrompt,     setUserPrompt]     = useState(() => getCurrentProject()?.scriptNotes ?? "");
  // Who narrates: kept on the server, per connected channel, with an account-wide default ("" = the default). The browser copy is only
  // the fallback for when the server cannot be reached.
  const [persona,        setPersona]        = useState(() => { try { return localStorage.getItem("clipify_persona") ?? ""; } catch { return ""; } });
  const [personaTarget,  setPersonaTarget]  = useState("");
  const [channels,       setChannels]       = useState<{ id: string; label: string; persona: string }[]>([]);
  const [defaultPersona, setDefaultPersona] = useState<string | null>(null);
  const [personaSaved,   setPersonaSaved]   = useState(false);
  useEffect(() => {
    Promise.all([
      loadPreferences(),
      apiFetch<{ id: string; platform: string; display_name: string | null; persona?: string }[]>("/accounts").catch(() => []),
    ]).then(([prefs, accounts]) => {
      const def = prefs?.default_persona ?? "";
      setDefaultPersona(prefs ? def : null);
      setChannels(accounts.map((a) => ({ id: a.id, label: `${a.platform === "youtube" ? "YouTube" : "Facebook"}: ${a.display_name ?? "channel"}`, persona: a.persona ?? "" })));
      if (prefs) setPersona((cur) => cur || def);
    });
  }, []);
  const chooseChannel = (id: string) => {
    setPersonaTarget(id);
    const ch = channels.find((c) => c.id === id);
    setPersona(id ? (ch?.persona || defaultPersona || "") : (defaultPersona ?? ""));
  };
  const savePersona = async () => {
    try { localStorage.setItem("clipify_persona", persona); } catch { /* optional */ }
    try {
      if (personaTarget) {
        await apiFetch(`/accounts/${personaTarget}/persona`, { method: "PUT", body: JSON.stringify({ persona }) });
        setChannels((cs) => cs.map((c) => (c.id === personaTarget ? { ...c, persona } : c)));
      } else if (defaultPersona !== null) {
        await apiFetch("/preferences", { method: "PUT", body: JSON.stringify({ default_persona: persona }) });
        setDefaultPersona(persona);
        resetPreferencesCache();
      } else { return; }
      setPersonaSaved(true);
      setTimeout(() => setPersonaSaved(false), 1800);
    } catch { /* the line still applies to this script; saving is a convenience */ }
  };
  const [hookScores,     setHookScores]     = useState<Record<number, number>>({});
  const [scoringHook,    setScoringHook]    = useState<number | null>(null);
  const [restoring,      setRestoring]      = useState(false);
  const [hookStyleOf,    setHookStyleOf]    = useState("");
  const [hooksLoading,   setHooksLoading]   = useState(false);
  const [hooksError,     setHooksError]     = useState("");
  // Every hook shown so far this session, so each regenerate asks for
  // genuinely different ones instead of cycling back.
  const [seenHooks,      setSeenHooks]      = useState<string[]>([]);

  // A script generated earlier this project only lived in this component's
  // local `result` state — navigating away (e.g. to reconnect an account)
  // and back remounted this page with `result` reset to null, even though
  // the script was safely saved as an Artifact. Restore it from the backend
  // so the user can move back and forth through their project without
  // anything looking "lost".
  useEffect(() => {
    const projectId = getCurrentProject()?.projectId;
    if (!projectId || result) return;
    setRestoring(true);
    const query = isDual ? `?platform=${platform}` : "";
    apiFetch<PipelineStateResponse>(`/pipeline/by-project/${projectId}${query}`)
      .then(async (pipe) => {
        const latest = pipe.stages.script?.latest;
        if (!latest) return;
        const blob = await apiFetchBlob(`/projects/${projectId}/versions/${latest.id}/download`);
        const scriptText = await blob.text();
        const hooks = latest.artifact_metadata?.hooks ?? [];
        const wordCount = latest.artifact_metadata?.word_count ?? scriptText.trim().split(/\s+/).filter(Boolean).length;
        setResult({ script: scriptText, hooks, word_count: wordCount, estimated_duration: estimatedDurationLabel(wordCount) });
      })
      .catch(() => { /* no saved script yet for this platform — fine, fresh form */ })
      .finally(() => setRestoring(false));
    // Re-runs when the platform toggle changes (changePlatform clears
    // `result` first) — otherwise only once per mount, same as before.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [platform]);

  const regenerateHooks = async (styleOf: string) => {
    if (!result) return;
    setHooksLoading(true);
    setHooksError("");
    try {
      const projectId = getCurrentProject()?.projectId;
      const res = await apiFetch<{ hooks: string[]; style_of: string }>("/script/hooks", {
        method: "POST",
        body: JSON.stringify({
          topic, script: result.script, platform, tone, language: languageLabel(language),
          style_of: styleOf.trim(), exclude: [...seenHooks, ...result.hooks],
          ...(projectId ? { project_id: projectId } : {}),
        }),
      });
      setSeenHooks((prev) => [...prev, ...result.hooks]);
      setResult({ ...result, hooks: res.hooks });
      setSelectedHook(0);
      setHookScores({});
    } catch (e: unknown) {
      setHooksError(e instanceof Error ? e.message : "Could not regenerate hooks");
    } finally {
      setHooksLoading(false);
    }
  };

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
      // Only "Enhance" (custom instructions typed in) should reuse the
      // existing script as a base to tweak — plain "Regenerate" (no
      // instructions, just changed a setting like style/tone/language) must
      // do a fresh generation, or the backend's enhance path barely touches
      // the old text and silently ignores whatever setting was just changed.
      const currentScript = userPrompt.trim() ? (result?.script ?? "") : "";
      const scriptData = await apiFetch<Result>("/script/generate", {
        method: "POST",
        body: JSON.stringify({
          topic, platform, style, tone, duration, user_prompt: userPrompt, current_script: currentScript, persona,
          language: languageLabel(language),
          ...(projectId ? { project_id: projectId } : {}),
          ...(styleRefs.length ? { reference_ids: styleRefs, style_strength: styleStrength } : {}),
        }),
      });
      // the viewer notes from "Make this next" have now been used; clear them so a later Regenerate starts fresh
      updateCurrentProject({ language, scriptNotes: undefined });
      if (startProject?.scriptNotes && userPrompt === startProject.scriptNotes) setUserPrompt("");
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
        ${current === value ? "opt opt-on" : "opt"}`}
    >
      {children}
    </button>
  );

  return (
    <DashboardLayout>
      <div className="flex h-full flex-col">
        <PageHeader
          icon={Sparkles}
          title="Script Engine"
          subtitle="AI-powered scripts optimized for short-form video"
          stepper={<PipelineStepper current="script" />}
          actions={
            <button
              onClick={generate}
              disabled={loading}
              className="relative overflow-hidden flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground shadow-md shadow-primary/30 hover:brightness-110 active:scale-95 transition-all disabled:opacity-50"
            >
              {loading
                ? <><Loader2 size={13} className="animate-spin" /> {result ? "Enhancing…" : "Generating…"}</>
                : result && userPrompt.trim()
                  ? <><Wand2 size={13} /> Enhance</>
                  : result
                  ? <>Regenerate</>
                  : <><Sparkles size={13} /> Generate</>}
            </button>
          }
        />

        <div className="flex-1 overflow-y-auto px-6 py-5 animate-in fade-in slide-in-from-bottom-1 duration-300">
          {styleRefs.length > 0 && (
            <div className="mb-4 flex flex-wrap items-center gap-2 rounded-lg border border-primary/30 bg-primary/5 px-3 py-2 text-xs text-foreground">
              <Sparkles size={13} className="text-primary" />
              <span>Writing in the style of: <span className="font-semibold">{(getCurrentProject()?.referenceLabels ?? []).join(", ") || "your reference"}</span> — same structure, tone and pacing, new words.</span>
              <div className="ml-auto flex items-center gap-1" title="Light borrows only the opening and ending. Balanced also uses the structure. Strong also follows tone and pacing. The wording is always new.">
                {(["light", "balanced", "strong"] as const).map((lvl) => (
                  <button
                    key={lvl}
                    onClick={() => setStyleStrength(lvl)}
                    className={`rounded-md px-2 py-0.5 capitalize transition-colors ${styleStrength === lvl ? "bg-primary font-semibold text-primary-foreground shadow-sm" : "text-foreground hover:bg-primary/10"}`}
                  >{lvl}</button>
                ))}
              </div>
              <button
                className="text-muted-foreground hover:text-foreground"
                onClick={() => { updateCurrentProject({ referenceIds: [], referenceLabels: [] }); setStyleRefs([]); }}
              >Stop using it</button>
            </div>
          )}
          <PreviousVideos className="mb-4" />
          {/* Two-column layout */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">

            {/* LEFT — Settings */}
            <div className={`${cardClass} border-t-2 border-t-primary/50`}>
              <div className="flex items-center gap-3 mb-4">
                <div className="rounded-lg bg-primary/10 p-2 text-primary"><FileText size={16} /></div>
                <h2 className="text-sm font-semibold">Script Settings</h2>
              </div>
              <div className="flex flex-col gap-4">
                <div>
                  <label className={labelClass}>Topic</label>
                  <textarea
                    rows={3}
                    className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary"
                    placeholder="What is your video about? e.g. Top 5 AI tools for students..."
                    value={topic}
                    onChange={(e) => setTopic(e.target.value)}
                  />
                </div>
                <div className="grid grid-cols-2 gap-4">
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
                    <label className={labelClass}>Tone</label>
                    <select className={selectClass} value={tone} onChange={(e) => setTone(e.target.value)}>
                      <option value="casual">Casual</option>
                      <option value="formal">Formal</option>
                      <option value="energetic">Energetic</option>
                    </select>
                  </div>
                </div>
                <div>
                  <label className={labelClass}>Narrator persona <span className="text-muted-foreground font-normal">(optional, saved to your account)</span></label>
                  {channels.length > 0 && (
                    <select className={selectClass + " mb-2"} value={personaTarget} onChange={(e) => chooseChannel(e.target.value)} aria-label="Whose persona">
                      <option value="">All my videos (default)</option>
                      {channels.map((c) => <option key={c.id} value={c.id}>For {c.label}</option>)}
                    </select>
                  )}
                  <input
                    className={selectClass}
                    placeholder="e.g. a friendly science teacher"
                    maxLength={120}
                    value={persona}
                    onChange={(e) => setPersona(e.target.value)}
                    onBlur={savePersona}
                  />
                  {personaSaved && <p className="mt-1 text-[11px] text-emerald-500">Saved</p>}
                </div>
                <div>
                  <label className={labelClass}>Platform</label>
                  <div className="flex gap-2">
                    <ToggleBtn value="youtube" current={platform} onChange={changePlatform}>
                      <Monitor size={14} /> YouTube Shorts
                    </ToggleBtn>
                    <ToggleBtn value="facebook" current={platform} onChange={changePlatform}>
                      <Monitor size={14} /> Facebook Reels
                    </ToggleBtn>
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className={labelClass}>Duration</label>
                    <select className={selectClass} value={duration} onChange={(e) => setDuration(e.target.value)}>
                      <option value="30">30s</option>
                      <option value="60">60s</option>
                      <option value="90">90s</option>
                    </select>
                  </div>
                  <div>
                    <label className={labelClass}>Language</label>
                    <select className={selectClass} value={language} onChange={(e) => setLanguage(e.target.value)}>
                      {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
                    </select>
                  </div>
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
                    rows={2}
                    className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary"
                    placeholder={result
                      ? "e.g. Make it funnier, add a CTA at the end..."
                      : "e.g. Include a joke, start with a question..."}
                    value={userPrompt}
                    onChange={(e) => setUserPrompt(e.target.value)}
                  />
                </div>
              </div>
            </div>

            {/* RIGHT — Live Preview */}
            <div className={`${cardClass} border-t-2 border-t-primary/50 flex flex-col`}>
              <div className="flex items-center gap-3 mb-4">
                <div className="rounded-lg bg-primary/10 p-2 text-primary"><Sparkles size={16} /></div>
                <h2 className="text-sm font-semibold">Live Preview</h2>
              </div>

              {restoring ? (
                <div className="flex flex-1 flex-col items-center justify-center text-center gap-3 py-10">
                  <Loader2 size={24} className="animate-spin text-primary" />
                  <p className="text-sm text-muted-foreground">Restoring your saved script…</p>
                </div>
              ) : !result ? (
                <div className="flex flex-1 flex-col items-center justify-center text-center gap-3 py-10">
                  <Sparkles size={28} className="text-muted-foreground/40" />
                  <p className="text-sm text-muted-foreground">Your script will appear here</p>
                </div>
              ) : (
                <div className="flex flex-col gap-3">
                  <div className="relative">
                    <div className="max-h-[28rem] min-h-[14rem] overflow-y-auto rounded-lg border border-border bg-background p-4 text-sm leading-relaxed text-foreground">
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
                  {result.platform_note && (
                    <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 p-3 text-xs text-sky-500">{result.platform_note}</div>
                  )}
                  {result.safety_notice && (
                    <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-500">{result.safety_notice}</div>
                  )}
                  {!!result.fact_check?.length && (
                    <div className="rounded-lg border border-border bg-secondary/50 p-3 text-xs text-muted-foreground">
                      <span className="font-medium text-foreground">Check before you publish:</span> the AI wrote these numbers or years and nobody supplied them, so they may be wrong: {result.fact_check.join(", ")}.
                    </div>
                  )}

                  {/* Hooks — horizontal-scroll row instead of a separate full-width section */}
                  <div className="pt-1">
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <p className="text-xs font-medium text-muted-foreground flex items-center gap-1.5">
                        <Zap size={12} className="text-primary" /> Choose your opening hook
                      </p>
                      <button
                        onClick={() => regenerateHooks("")}
                        disabled={hooksLoading}
                        className="flex items-center gap-1.5 rounded-lg bg-secondary px-2.5 py-1 text-xs font-medium text-foreground transition-colors hover:bg-secondary/80 disabled:opacity-50"
                      >
                        {hooksLoading ? <Loader2 size={11} className="animate-spin" /> : <RefreshCw size={11} />} Regenerate 3 hooks
                      </button>
                    </div>
                    <div className="mb-3 flex flex-wrap items-center gap-2">
                      <input
                        value={hookStyleOf}
                        onChange={(e) => setHookStyleOf(e.target.value)}
                        onKeyDown={(e) => { if (e.key === "Enter" && hookStyleOf.trim() && !hooksLoading) regenerateHooks(hookStyleOf); }}
                        maxLength={80}
                        placeholder="Write hooks like… (e.g. MrBeast, Alex Hormozi)"
                        className="min-w-0 flex-1 rounded-lg border border-border bg-background px-3 py-1.5 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                      />
                      <button
                        onClick={() => regenerateHooks(hookStyleOf)}
                        disabled={hooksLoading || !hookStyleOf.trim()}
                        className="flex items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground transition-opacity hover:opacity-90 disabled:opacity-50"
                      >
                        <Wand2 size={11} /> In their style
                      </button>
                    </div>
                    {hooksError && <p className="mb-2 text-xs text-red-400">{hooksError}</p>}
                    <div className="flex gap-2.5 overflow-x-auto pb-1">
                      {result.hooks.map((hook, i) => (
                        <div
                          key={i}
                          onClick={() => setSelectedHook(i)}
                          className={`w-72 shrink-0 rounded-lg p-3.5 cursor-pointer transition-all ${selectedHook === i ? "opt-card opt-card-on" : "opt-card"}`}
                        >
                          <div className="flex items-center justify-between mb-2">
                            <span className="inline-block rounded-full bg-primary/10 border border-primary/20 px-2 py-0.5 text-xs text-primary">
                              Hook {i + 1}
                            </span>
                            {hookScores[i] !== undefined ? (
                              <span className="flex items-center gap-1 text-xs font-semibold tabular-nums text-primary">
                                <Gauge size={11} /> {Math.round(hookScores[i])}
                              </span>
                            ) : (
                              <button
                                onClick={(e) => { e.stopPropagation(); scoreHook(i, hook); }}
                                disabled={scoringHook === i}
                                className="flex items-center gap-1 text-xs text-muted-foreground hover:text-primary transition-colors"
                              >
                                {scoringHook === i ? <Loader2 size={10} className="animate-spin" /> : <Gauge size={10} />} Score
                              </button>
                            )}
                          </div>
                          <p className="text-xs leading-relaxed text-foreground line-clamp-5">{hook}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>

          {error && (
            <div className="mt-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">{error}</div>
          )}

          {result && (
            <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card p-4">
              <button
                onClick={() => {
                  updateCurrentProject({ script: result.script, selectedHook: result.hooks[selectedHook] });
                  navigate("/voice");
                }}
                className="relative overflow-hidden flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground shadow-md shadow-primary/30 hover:brightness-110 active:scale-95 transition-all"
              >
                Send to Voice Studio →
              </button>
              <span className="text-xs text-muted-foreground">Script ready · {result.word_count} words</span>
            </div>
          )}
        </div>
      </div>
    </DashboardLayout>
  );
};

export default Script;
