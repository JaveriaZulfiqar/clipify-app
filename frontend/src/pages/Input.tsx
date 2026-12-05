import { useState, useRef, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { Link as LinkIcon, Youtube, Upload, X, FileText, Globe, Settings2, Monitor, Mic2, Gauge, ArrowRight, CheckCircle2, Sparkles, TrendingUp, Hash, Loader2 } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { PageHeader } from "@/components/PageHeader";
import { PreviousVideos } from "@/components/PreviousVideos";
import { PipelineStepper } from "@/components/PipelineStepper";
import { apiFetch, apiFetchForm } from "@/lib/apiClient";
import { updateCurrentProject, ensureProjectId, startNewProject, getCurrentProject } from "@/lib/projectStore";
import { loadPreferences, resetPreferencesCache } from "@/lib/preferences";

type TrendingTopic = { title: string; hashtags: string[]; live_trends?: boolean };
type StyleProfile = { summary?: string; hook_patterns?: string[]; structure?: string[]; tone?: string; pacing?: string; call_to_action?: string };
type RefItem = {
  id: string; label: string; kind: "creator" | "video" | "image"; profile: StyleProfile | null;
  videos?: { title: string; views: number; url: string; words_read: boolean }[]; colours?: string[];
};

const Input = () => {
  // Pre-filled when the project was started from Analytics ("Make this next"), otherwise empty.
  const [topic, setTopic] = useState(() => getCurrentProject()?.topic ?? "");
  const [url, setUrl] = useState("");
  const [platform, setPlatform] = useState("YouTube Shorts");
  const [tone, setTone] = useState("Formal");
  const [speed, setSpeed] = useState("1x");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<null | Record<string, string>>(null);
  const [error, setError] = useState("");
  const [trendingTopics, setTrendingTopics] = useState<TrendingTopic[]>([]);
  const [trendLoading, setTrendLoading]     = useState(false);
  // Ideas are fetched when a thought is finished (sentence end, leaving the box, or the button), not on every keystroke.
  const lastIdeasQuery = useRef("");
  // Country whose trends the ideas follow: the saved choice, else a guess from the browser's time zone (nothing is sent anywhere for the guess).
  const [countries, setCountries] = useState<{ code: string; name: string }[]>([]);
  const [country, setCountry] = useState("");
  const [countrySaved, setCountrySaved] = useState(false);
  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
        const [list, prefs] = await Promise.all([
          apiFetch<{ countries: { code: string; name: string }[]; default: string; guess: string }>(`/preferences/countries?tz=${encodeURIComponent(tz)}`),
          loadPreferences(),
        ]);
        if (!alive) return;
        setCountries(list.countries);
        setCountry(prefs?.country || list.guess || list.default);
        setCountrySaved(!!prefs?.country);
      } catch { /* the ideas still work with the server default */ }
    })();
    return () => { alive = false; };
  }, []);
  const changeCountry = async (code: string) => {
    setCountry(code); setCountrySaved(true);
    try {
      await apiFetch("/preferences", { method: "PUT", body: JSON.stringify({ country: code }) });
      resetPreferencesCache();
    } catch { /* the choice still applies to this search */ }
    if (topic.trim().length >= 3) fetchIdeas(topic, true, code);
  };
  const ideasRequest = useRef(0);
  const [refs, setRefs] = useState<RefItem[]>([]);
  const [creatorUrl, setCreatorUrl] = useState("");
  const [refNote, setRefNote] = useState("");
  const [pastedTranscript, setPastedTranscript] = useState("");
  const [refBusy, setRefBusy] = useState("");
  const [refError, setRefError] = useState("");

  const analyseCreator = async () => {
    if (!creatorUrl.trim()) return;
    setRefError(""); setRefBusy("Looking up their top 3 videos and reading how they're made… about 20 seconds");
    try {
      const r = await apiFetch<{ reference_id: string; label: string; profile: StyleProfile; videos: RefItem["videos"] }>("/input/reference/creator", {
        method: "POST", body: JSON.stringify({ url: creatorUrl.trim(), transcript_text: pastedTranscript }),
      });
      setRefs((prev) => [...prev.filter((x) => x.kind !== "creator"), { id: r.reference_id, label: r.label, kind: "creator", profile: r.profile, videos: r.videos }]);
      setCreatorUrl(""); setPastedTranscript("");
    } catch (e: unknown) { setRefError(e instanceof Error ? e.message : "Could not analyse that channel"); }
    finally { setRefBusy(""); }
  };

  const addMedia = async (file: File) => {
    setRefError(""); setRefBusy("Reading your reference… a video can take about a minute");
    try {
      const form = new FormData(); form.append("file", file); form.append("note", refNote);
      const r = await apiFetchForm<{ reference_id: string; kind: "video" | "image"; label: string; profile: StyleProfile | null; colours?: string[] }>("/input/reference/media", form);
      setRefs((prev) => [...prev.filter((x) => x.kind !== r.kind), { id: r.reference_id, label: r.label, kind: r.kind, profile: r.profile, colours: r.colours }]);
    } catch (e: unknown) { setRefError(e instanceof Error ? e.message : "Could not read that file"); }
    finally { setRefBusy(""); }
  };

  // One model call (cached on the server) for ideas around what was typed. Stale answers are ignored.
  const fetchIdeas = async (text: string, force = false, countryCode = country) => {
    const q = text.trim();
    if (q.length < 3) { setTrendingTopics([]); return; }
    if (!force && q === lastIdeasQuery.current) return;
    lastIdeasQuery.current = q;
    const mine = ++ideasRequest.current;
    setTrendLoading(true);
    try {
      const platformVal = platform === "YouTube Shorts" ? "youtube" : "facebook";
      const topics = await apiFetch<TrendingTopic[]>("/script/trending", {
        method: "POST",
        body: JSON.stringify({ query: q, platform: platformVal, country: countryCode || undefined }),
      });
      if (mine === ideasRequest.current) setTrendingTopics(topics);
    } catch { /* silent fail */ }
    finally { if (mine === ideasRequest.current) setTrendLoading(false); }
  };

  const inputClass =
    "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary";
  const labelClass = "text-sm font-medium text-foreground mb-2 block";
  const cardClass = "rounded-xl border border-border bg-card p-5";

  const postJSON = (endpoint: string, data: Record<string, string>) =>
    apiFetch<Record<string, string>>(`/input/${endpoint}`, {
      method: "POST",
      body: JSON.stringify(data),
    });

  const handleGenerate = async () => {
    setError("");
    setResult(null);
    if (!topic.trim() && !url.trim()) { setError("Please enter a topic or a URL"); return; }
    setLoading(true);
    try {
      const settings = { platform, tone, speed };
      const data = topic.trim()
        ? await postJSON("submit-text", { topic, ...settings })
        : await postJSON("submit-url", { url, ...settings });
      setResult(data);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setLoading(false);
    }
  };

  const handleFetch = async () => {
    if (!url.trim()) { setError("Please enter a URL"); return; }
    setError("");
    setLoading(true);
    try {
      const data = await postJSON("submit-url", { url, platform, tone, speed });
      setTopic(data.content);
      setResult(null);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not fetch URL");
    } finally {
      setLoading(false);
    }
  };

  const navigate = useNavigate();
  const wordCount = topic.trim().split(/\s+/).filter(Boolean).length;

  return (
    <DashboardLayout>
      <div className="flex h-full flex-col">
        <PageHeader
          icon={FileText}
          title="Content Studio"
          subtitle="Import your idea or extract content from any URL"
          stepper={<PipelineStepper current="input" />}
          actions={
            <button
              onClick={handleGenerate}
              disabled={loading}
              className="relative overflow-hidden flex items-center gap-2 rounded-lg bg-gradient-to-r from-primary to-accent-2 px-4 py-2 text-xs font-semibold text-primary-foreground shadow-md shadow-primary/25 hover:opacity-90 active:scale-95 transition-all disabled:opacity-50"
            >
              {loading ? <><Loader2 size={13} className="animate-spin" /> Processing…</> : <><span>Process &amp; Send to Script Engine</span><ArrowRight size={13} /></>}
            </button>
          }
        />

        <div className="flex-1 overflow-y-auto px-6 py-5 animate-in fade-in slide-in-from-bottom-1 duration-300">
          <PreviousVideos className="mb-4" />

          {/* Two top cards */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className={`${cardClass} border-t-2 border-t-primary/50`}>
              <div className="flex items-center gap-3 mb-3">
                <div className="rounded-lg bg-primary/10 p-2 text-primary"><FileText size={16} /></div>
                <h2 className="text-sm font-semibold text-foreground">Enter Your Topic</h2>
              </div>
              <div className="relative">
                <textarea
                  rows={5}
                  className={inputClass}
                  placeholder="Describe your video idea or paste your script topic here..."
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                  onKeyUp={(e) => { if (/[.?!]\s*$/.test(e.currentTarget.value) || e.key === "Enter") fetchIdeas(e.currentTarget.value); }}
                  onBlur={(e) => fetchIdeas(e.currentTarget.value)}
                />
              </div>
              <div className="flex items-center justify-between mt-1">
                <span className="text-xs text-muted-foreground">
                  {wordCount} words
                  <button type="button" onClick={() => fetchIdeas(topic, true)} className="ml-3 text-primary hover:underline">Suggest ideas</button>
                </span>
                {countries.length > 0 && (
                  <label className="flex items-center gap-1 text-xs text-muted-foreground" title={countrySaved ? "Trends for this country" : "Guessed from your time zone: pick your country to save it"}>
                    <Globe size={11} className="text-primary" /> Trends for
                    <select
                      value={country}
                      onChange={(e) => changeCountry(e.target.value)}
                      className="rounded border border-border bg-background px-1 py-0.5 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                      aria-label="Country for trending ideas"
                    >
                      {countries.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
                    </select>
                  </label>
                )}
                {trendLoading && (
                  <span className="flex items-center gap-1 text-xs text-primary">
                    <Loader2 size={11} className="animate-spin" /> Fetching trends...
                  </span>
                )}
              </div>
              {trendingTopics.length > 0 && (
                <div className="mt-3">
                  <div className="flex items-center gap-1.5 mb-2">
                    <TrendingUp size={12} className="text-primary" />
                    <span className="text-xs font-medium text-primary">Trending suggestions — click to use</span>
                  </div>
                  {trendingTopics.some((t) => t.live_trends === false) && (
                    <p className="mb-2 text-[11px] text-amber-500">Live trend data did not answer just now, so these ideas come from general knowledge. Try again in a minute for trend-based ideas.</p>
                  )}
                  <div className="flex flex-col gap-2 max-h-40 overflow-y-auto pr-1">
                    {trendingTopics.map((t, i) => (
                      <button
                        key={i}
                        onClick={() => { lastIdeasQuery.current = t.title.trim(); setTopic(t.title); setTrendingTopics([]); }}
                        className="text-left rounded-lg border border-border bg-background hover:border-primary/50 hover:bg-primary/5 px-3 py-2 transition-colors group"
                      >
                        <p className="text-xs font-medium text-foreground group-hover:text-primary transition-colors">{t.title}</p>
                        <div className="flex flex-wrap gap-1 mt-1">
                          {t.hashtags.slice(0, 3).map((tag) => (
                            <span key={tag} className="inline-flex items-center gap-0.5 rounded-full bg-primary/10 px-1.5 py-0.5 text-xs text-primary">
                              <Hash size={8} />{tag.replace("#", "")}
                            </span>
                          ))}
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className={`${cardClass} border-t-2 border-t-primary/50`}>
              <div className="flex items-center gap-3 mb-3">
                <div className="rounded-lg bg-primary/10 p-2 text-primary"><Globe size={16} /></div>
                <h2 className="text-sm font-semibold text-foreground">Import from URL</h2>
              </div>
              <label className={labelClass}>Article or Blog URL</label>
              <input
                type="text"
                className={inputClass}
                placeholder="https://yourblog.com/article"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
              />
              <p className="text-xs text-muted-foreground mt-2 mb-3">We read the article and turn it into a short brief</p>
              <button
                onClick={handleFetch}
                disabled={loading}
                className="flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:bg-primary/90 transition-colors disabled:opacity-50"
              >
                <LinkIcon size={15} /> Fetch Content
              </button>
              <div className="mt-3 flex flex-col gap-1">
                {["News, blogs and articles", "Keeps the story, drops menus and ads", "Headline, main point and key facts"].map((t) => (
                  <span key={t} className="text-xs text-muted-foreground flex items-center gap-1.5"><CheckCircle2 size={11} className="text-primary shrink-0" />{t}</span>
                ))}
              </div>
            </div>
          </div>

          {/* Style reference */}
          <div className={`${cardClass} mt-4 border-t-2 border-t-primary/50`}>
            <div className="flex items-center gap-3 mb-1">
              <div className="rounded-lg bg-primary/10 p-2 text-primary"><Youtube size={16} /></div>
              <h2 className="text-sm font-semibold text-foreground">Write like a creator you admire <span className="font-normal text-muted-foreground">(optional)</span></h2>
            </div>
            <p className="text-xs text-muted-foreground mb-3">
              Paste a YouTube creator's page and we read how their three most-viewed videos are built — hooks, structure, tone, pacing — then write your script the same way, in new words on your topic. We match the style, not the sentences: copying another creator's script word for word would break copyright and YouTube's reused-content rules.
            </p>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div>
                <label className={labelClass}>Creator's YouTube page</label>
                <div className="flex gap-2">
                  <input className={inputClass} placeholder="https://www.youtube.com/@creatorname" value={creatorUrl} onChange={(e) => setCreatorUrl(e.target.value)} />
                  <button onClick={analyseCreator} disabled={!creatorUrl.trim() || !!refBusy} className="shrink-0 rounded-lg bg-primary px-3 text-xs font-semibold text-primary-foreground hover:bg-primary/90 disabled:opacity-50">Analyse top 3</button>
                </div>
                <p className="mt-1.5 text-[11px] text-muted-foreground">Uses your connected YouTube account to read public channel data — connect it on the Accounts page first.</p>
                <textarea
                  className={`${inputClass} mt-2`} rows={2} value={pastedTranscript} onChange={(e) => setPastedTranscript(e.target.value)}
                  placeholder="Optional but better: paste the transcript of one of their videos (YouTube → … → Show transcript). YouTube often blocks us from reading it automatically."
                />
              </div>
              <div>
                <label className={labelClass}>Your own reference video or image</label>
                <input className={`${inputClass} mb-2`} placeholder="What should we take from it? (optional, e.g. the pacing, the colours)" value={refNote} onChange={(e) => setRefNote(e.target.value)} />
                <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-border bg-secondary px-3 py-2 text-xs font-medium text-foreground hover:bg-secondary/80">
                  <Upload size={13} /> Choose a video or image
                  <input type="file" accept="video/*,image/*" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) addMedia(f); }} />
                </label>
              </div>
            </div>
            {refBusy && <p className="mt-3 flex items-center gap-2 text-xs text-foreground"><Loader2 size={13} className="animate-spin" /> {refBusy}</p>}
            {refError && <p className="mt-3 text-xs text-red-400">{refError}</p>}
            {refs.map((r) => (
              <div key={r.id} className="mt-3 rounded-lg border border-primary/30 bg-primary/5 p-3 text-xs">
                <div className="flex items-start gap-2">
                  <CheckCircle2 size={14} className="mt-0.5 shrink-0 text-primary" />
                  <div className="min-w-0 flex-1">
                    <p className="font-semibold text-foreground">{r.label}</p>
                    {r.profile?.summary && <p className="mt-0.5 text-muted-foreground">{r.profile.summary}</p>}
                    {r.profile?.hook_patterns && r.profile.hook_patterns.length > 0 && (
                      <p className="mt-1 text-muted-foreground"><span className="font-medium text-foreground">Hooks:</span> {r.profile.hook_patterns.slice(0, 3).join(" · ")}</p>
                    )}
                    {r.profile?.tone && <p className="mt-0.5 text-muted-foreground"><span className="font-medium text-foreground">Tone:</span> {r.profile.tone}</p>}
                    {r.colours && <div className="mt-1 flex gap-1">{r.colours.map((c) => <span key={c} className="h-4 w-4 rounded-full border border-border" style={{ background: c }} />)}</div>}
                    {r.videos && (
                      <ul className="mt-1.5 flex flex-col gap-0.5">
                        {r.videos.map((v) => (
                          <li key={v.url} className="truncate text-muted-foreground">
                            <a href={v.url} target="_blank" rel="noreferrer" className="text-primary hover:underline">{v.title}</a> · {v.views.toLocaleString()} views{v.words_read ? "" : " · spoken words not available, judged from title and description"}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                  <button title="Remove" onClick={() => setRefs((prev) => prev.filter((x) => x.id !== r.id))} className="text-muted-foreground hover:text-foreground"><X size={14} /></button>
                </div>
              </div>
            ))}
            {refs.length > 0 && <p className="mt-2 text-[11px] text-muted-foreground">These will be used when you press "Send to Script Engine".</p>}
          </div>

          {/* Settings Card */}
          <div className={`${cardClass} mt-4 bg-gradient-to-br from-card to-secondary`}>
            <div className="flex items-center gap-3 mb-4">
              <div className="rounded-lg bg-primary/10 p-2 text-primary"><Settings2 size={16} /></div>
              <h2 className="text-sm font-semibold text-foreground">Production Settings</h2>
            </div>
            <div className="grid grid-cols-1 gap-5 sm:grid-cols-3">
              <div>
                <Monitor size={15} className="text-primary mb-1.5" />
                <label className={labelClass}>Platform</label>
                <select className={inputClass} value={platform} onChange={(e) => setPlatform(e.target.value)}>
                  <option>YouTube Shorts</option>
                  <option>Facebook Reels</option>
                </select>
              </div>
              <div>
                <Mic2 size={15} className="text-primary mb-1.5" />
                <label className={labelClass}>Tone</label>
                <select className={inputClass} value={tone} onChange={(e) => setTone(e.target.value)}>
                  <option>Formal</option>
                  <option>Casual</option>
                  <option>Energetic</option>
                </select>
              </div>
              <div>
                <Gauge size={15} className="text-primary mb-1.5" />
                <label className={labelClass}>Speed</label>
                <select className={inputClass} value={speed} onChange={(e) => setSpeed(e.target.value)}>
                  <option>0.75x</option>
                  <option>1x</option>
                  <option>1.25x</option>
                  <option>1.5x</option>
                </select>
              </div>
            </div>
          </div>

          {error && (
            <div className="mt-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">
              {error}
            </div>
          )}

          {result && (
            <div className="mt-4 rounded-xl border border-primary/30 bg-primary/10 p-5">
              <div className="flex items-center gap-3 mb-3">
                <CheckCircle2 size={22} className="text-primary" />
                <div>
                  <h3 className="text-sm font-semibold text-primary">Content Ready ✓</h3>
                  <div className="flex items-center gap-1.5 mt-0.5">
                    <span className="w-2 h-2 rounded-full bg-primary animate-pulse" />
                    <span className="text-xs text-muted-foreground">Ready for Script Generation</span>
                  </div>
                </div>
              </div>
              <p className="text-sm text-foreground mb-3 whitespace-pre-line">
                {result.content.length > 700 ? result.content.slice(0, 700) + "..." : result.content}
              </p>
              {result.safety_notice && (
                <div className="mb-3 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-500">
                  Sensitive topic. {result.safety_notice} The script will be written in a calm, factual way, but check YouTube's rules before you publish.
                </div>
              )}
              <div className="flex flex-wrap gap-2 mb-3">
                {[result.platform, result.tone, result.speed].map((val) => (
                  <span key={val} className="rounded-md border border-primary/30 bg-primary/10 px-2 py-1 text-xs text-primary">{val}</span>
                ))}
              </div>
              <button
                onClick={async () => {
                  // Content Studio always represents a fresh piece of content
                  // — without resetting here, a stale projectId left over
                  // from an earlier pipeline run gets silently reused, and
                  // what the user experiences as "several new projects" all
                  // collapse into new versions of one old backend Project
                  // instead of actually showing up as separate projects.
                  startNewProject();
                  // The project is named after the first line: for a link, that is the article's headline (not the whole text).
                  try { await ensureProjectId(result.content.split("\n")[0], result.platform); } catch { /* proceed without a saved project */ }
                  updateCurrentProject({
                    referenceIds: refs.map((r) => r.id),
                    referenceLabels: refs.map((r) => r.label),
                    topic: result.content,
                    platform: result.platform,
                    tone: result.tone,
                    speed: result.speed,
                  });
                  navigate("/script");
                }}
                className="mt-1 w-full flex items-center justify-center gap-2 rounded-lg bg-gradient-to-r from-primary to-accent-2 px-4 py-2.5 text-sm font-semibold text-primary-foreground hover:opacity-90 transition-opacity"
              >
                <Sparkles size={15} /> Send to Script Engine →
              </button>
            </div>
          )}
        </div>
      </div>
    </DashboardLayout>
  );
};

export default Input;
