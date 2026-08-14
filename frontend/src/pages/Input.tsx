import { useState, useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { Link, FileText, Globe, Settings2, Monitor, Mic2, Gauge, ArrowRight, CheckCircle2, Sparkles, TrendingUp, Hash, Loader2 } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { apiFetch } from "@/lib/apiClient";
import { updateCurrentProject, ensureProjectId } from "@/lib/projectStore";

type TrendingTopic = { title: string; hashtags: string[] };

const Input = () => {
  const [topic, setTopic] = useState("");
  const [url, setUrl] = useState("");
  const [platform, setPlatform] = useState("YouTube Shorts");
  const [tone, setTone] = useState("Formal");
  const [speed, setSpeed] = useState("1x");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<null | Record<string, string>>(null);
  const [error, setError] = useState("");
  const [trendingTopics, setTrendingTopics] = useState<TrendingTopic[]>([]);
  const [trendLoading, setTrendLoading]     = useState(false);
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    if (!topic.trim() || topic.trim().length < 3) { setTrendingTopics([]); return; }
    debounceRef.current = setTimeout(async () => {
      setTrendLoading(true);
      try {
        const platformVal = platform === "YouTube Shorts" ? "youtube" : "facebook";
        const topics = await apiFetch<TrendingTopic[]>("/script/trending", {
          method: "POST",
          body: JSON.stringify({ query: topic.trim(), platform: platformVal }),
        });
        setTrendingTopics(topics);
      } catch { /* silent fail */ }
      finally { setTrendLoading(false); }
    }, 600);
  }, [topic, platform]);

  const inputClass =
    "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary";
  const labelClass = "text-sm font-medium text-foreground mb-2 block";
  const cardClass = "rounded-xl border border-border bg-card p-6";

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
      <div className="mx-auto max-w-7xl px-6 py-8">

        {/* Header */}
        <div className="relative overflow-hidden mb-8">
          <div className="absolute -top-4 -left-4 w-24 h-24 bg-primary/20 rounded-full blur-2xl" />
          <h1 className="relative text-3xl font-bold bg-gradient-to-r from-primary to-emerald-300 bg-clip-text text-transparent">
            Content Studio
          </h1>
          <p className="text-sm text-muted-foreground mt-1">Import your idea or extract content from any URL</p>
          {topic.trim() && (
            <button
              onClick={async () => {
                try { await ensureProjectId(topic, platform); } catch { /* proceed without a saved project */ }
                updateCurrentProject({ topic });
                navigate("/script");
              }}
              className="text-xs text-primary hover:underline flex items-center gap-1 mt-1"
            >
              <Sparkles size={12} /> Continue to Script Engine →
            </button>
          )}
        </div>

        {/* Two top cards */}
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2">

          {/* LEFT — Text Input */}
          <div className={`${cardClass} border-t-2 border-t-primary/50`}>
            <div className="flex items-center gap-3 mb-4">
              <div className="rounded-lg bg-primary/10 p-2 text-primary"><FileText size={16} /></div>
              <h2 className="text-base font-semibold text-foreground">Enter Your Topic</h2>
            </div>
            <label className={labelClass}>Video Topic or Script</label>
            <textarea
              rows={6}
              className={inputClass}
              placeholder="Describe your video idea or paste your script topic here..."
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
            />
            <div className="flex items-center justify-between mt-1">
              <span className="text-xs text-muted-foreground">{wordCount} words</span>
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
                <div className="flex flex-col gap-2 max-h-48 overflow-y-auto pr-1">
                  {trendingTopics.map((t, i) => (
                    <button
                      key={i}
                      onClick={() => { setTopic(t.title); setTrendingTopics([]); }}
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

          {/* RIGHT — URL Input */}
          <div className={`${cardClass} border-t-2 border-t-primary/50`}>
            <div className="flex items-center gap-3 mb-4">
              <div className="rounded-lg bg-primary/10 p-2 text-primary"><Globe size={16} /></div>
              <h2 className="text-base font-semibold text-foreground">Import from URL</h2>
            </div>
            <label className={labelClass}>Article or Blog URL</label>
            <input
              type="text"
              className={inputClass}
              placeholder="https://yourblog.com/article"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
            />
            <p className="text-xs text-muted-foreground mt-2 mb-4">We will extract the content automatically</p>
            <button
              onClick={handleFetch}
              disabled={loading}
              className="flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:bg-primary/90 transition-colors disabled:opacity-50"
            >
              <Link size={15} /> Fetch Content
            </button>
            <div className="mt-4 flex flex-col gap-1.5">
              {["✓ Supports blogs & articles", "✓ Auto-cleans ads and scripts", "✓ Extracts up to 3000 characters"].map((t) => (
                <span key={t} className="text-xs text-muted-foreground flex items-center gap-1">{t}</span>
              ))}
            </div>
          </div>
        </div>

        {/* Settings Card */}
        <div className={`${cardClass} mt-6 bg-gradient-to-br from-card to-secondary`}>
          <div className="flex items-center gap-3 mb-5">
            <div className="rounded-lg bg-primary/10 p-2 text-primary"><Settings2 size={16} /></div>
            <h2 className="text-base font-semibold text-foreground">Production Settings</h2>
          </div>
          <div className="grid grid-cols-1 gap-6 sm:grid-cols-3">
            <div>
              <Monitor size={16} className="text-primary mb-2" />
              <label className={labelClass}>Platform</label>
              <select className={inputClass} value={platform} onChange={(e) => setPlatform(e.target.value)}>
                <option>YouTube Shorts</option>
                <option>Facebook Reels</option>
              </select>
            </div>
            <div>
              <Mic2 size={16} className="text-primary mb-2" />
              <label className={labelClass}>Tone</label>
              <select className={inputClass} value={tone} onChange={(e) => setTone(e.target.value)}>
                <option>Formal</option>
                <option>Casual</option>
                <option>Energetic</option>
              </select>
            </div>
            <div>
              <Gauge size={16} className="text-primary mb-2" />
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

        {/* Action Row */}
        <div className="mt-6">
          <div className="flex flex-wrap justify-center gap-3 mb-4">
            {["⚡ AI-Powered Analysis", "🔗 URL Content Extraction", "🎯 Platform Optimized"].map((t) => (
              <span key={t} className="rounded-full border border-primary/20 bg-primary/5 px-3 py-1 text-xs text-primary">{t}</span>
            ))}
          </div>
          <button
            onClick={handleGenerate}
            disabled={loading}
            className="w-full flex items-center justify-center gap-3 rounded-lg bg-gradient-to-r from-primary to-emerald-400 px-4 py-4 text-base font-semibold text-primary-foreground hover:opacity-90 transition-opacity shadow-lg shadow-primary/25 disabled:opacity-50"
          >
            {loading ? "Processing..." : <><span>Process Content &amp; Generate Script</span><ArrowRight size={18} /></>}
          </button>
          <p className="text-xs text-muted-foreground mt-2 text-center">
            Your content will be processed and sent to the Script Engine
          </p>
        </div>

        {/* Error */}
        {error && (
          <div className="mt-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">
            {error}
          </div>
        )}

        {/* Result */}
        {result && (
          <div className="mt-6 rounded-xl border border-primary/30 bg-primary/10 p-6">
            <div className="flex items-center gap-3 mb-3">
              <CheckCircle2 size={24} className="text-primary" />
              <div>
                <h3 className="text-base font-semibold text-primary">Content Ready ✓</h3>
                <div className="flex items-center gap-1.5 mt-0.5">
                  <span className="w-2 h-2 rounded-full bg-primary animate-pulse" />
                  <span className="text-xs text-muted-foreground">Ready for Script Generation</span>
                </div>
              </div>
            </div>
            <p className="text-sm text-foreground mb-4">
              {result.content.length > 300 ? result.content.slice(0, 300) + "..." : result.content}
            </p>
            <div className="flex flex-wrap gap-2 mb-4">
              {[result.platform, result.tone, result.speed].map((val) => (
                <span key={val} className="rounded-md border border-primary/30 bg-primary/10 px-2 py-1 text-xs text-primary">{val}</span>
              ))}
            </div>
            <button
              onClick={async () => {
                try { await ensureProjectId(result.content, result.platform); } catch { /* proceed without a saved project */ }
                updateCurrentProject({
                  topic: result.content,
                  platform: result.platform,
                  tone: result.tone,
                  speed: result.speed,
                });
                navigate("/script");
              }}
              className="mt-4 w-full flex items-center justify-center gap-2 rounded-lg bg-gradient-to-r from-primary to-emerald-400 px-4 py-3 text-sm font-semibold text-primary-foreground hover:opacity-90 transition-opacity shadow-lg shadow-primary/25"
            >
              <Sparkles size={16} /> Send to Script Engine →
            </button>
          </div>
        )}

      </div>
    </DashboardLayout>
  );
};

export default Input;
