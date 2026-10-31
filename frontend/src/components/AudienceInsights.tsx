import { useEffect, useState } from "react";
import { ArrowDown, ArrowRight, ArrowUp, ExternalLink, Eye, Heart, HelpCircle, Lightbulb, Loader2, MessageCircle, RefreshCw, Sparkles } from "lucide-react";
import { apiFetch } from "@/lib/apiClient";
import { formatWhen, type HistoryItem } from "@/components/PreviousVideos";

interface Comparison {
  engagement: "above" | "similar" | "below" | null;
  speed: "above" | "similar" | "below" | null;
  baseline_videos: number;
}
interface Insight {
  analyzed_at: string | null;
  comments_analyzed: number;
  sentiment: { positive: number; neutral: number; negative: number };
  themes: string[];
  questions: string[];
  suggestions: string[];
}
interface Row {
  video: HistoryItem & { engagement_rate: number | null; views_per_day: number | null; comparison: Comparison | null };
  insight: Insight | null;
}

const BAND_STYLE = {
  above: { icon: ArrowUp, text: "text-emerald-500", word: "above" },
  similar: { icon: ArrowRight, text: "text-muted-foreground", word: "in line with" },
  below: { icon: ArrowDown, text: "text-amber-500", word: "below" },
} as const;

function Band({ label, band }: { label: string; band: Comparison["engagement"] }) {
  if (!band) return null;
  const s = BAND_STYLE[band];
  const Icon = s.icon;
  return (
    <span className={`flex items-center gap-1 text-[11px] ${s.text}`}>
      <Icon size={11} /> {label} {s.word} your usual
    </span>
  );
}

function SentimentBar({ s }: { s: Insight["sentiment"] }) {
  const total = s.positive + s.neutral + s.negative;
  if (total === 0) return <p className="text-[11px] text-muted-foreground">No comments were read.</p>;
  const pct = (n: number) => `${Math.round((n / total) * 100)}%`;
  return (
    <div>
      <div className="flex h-2 w-full overflow-hidden rounded-full bg-secondary" role="img" aria-label={`${s.positive} positive, ${s.neutral} neutral, ${s.negative} negative comments`}>
        <div className="bg-emerald-500" style={{ width: pct(s.positive) }} />
        <div className="bg-muted-foreground/40" style={{ width: pct(s.neutral) }} />
        <div className="bg-amber-500" style={{ width: pct(s.negative) }} />
      </div>
      <p className="mt-1 text-[11px] text-muted-foreground">
        {s.positive} positive · {s.neutral} neutral · {s.negative} negative (of {total} comments read)
      </p>
    </div>
  );
}

/** What viewers say about each published video, how it compares with the creator's own history, and what to do next. */
export function AudienceInsights() {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [rowError, setRowError] = useState<Record<string, string>>({});

  useEffect(() => {
    apiFetch<Row[]>("/analytics/insights")
      .then(setRows)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Could not load audience insights"));
  }, []);

  const analyze = async (id: string) => {
    setBusy(id);
    setRowError((r) => ({ ...r, [id]: "" }));
    try {
      const insight = await apiFetch<Insight>(`/analytics/insights/${id}/analyze`, { method: "POST" });
      setRows((rs) => rs && rs.map((r) => (r.video.publish_job_id === id ? { ...r, insight } : r)));
    } catch (e: unknown) {
      setRowError((r) => ({ ...r, [id]: e instanceof Error ? e.message : "Could not analyze this video" }));
    } finally {
      setBusy(null);
    }
  };

  return (
    <section className="mb-6">
      <div className="mb-3 flex items-start gap-3">
        <div className="rounded-lg bg-primary/10 p-2 text-primary"><Sparkles size={16} /></div>
        <div>
          <h2 className="text-sm font-semibold">Audience insights</h2>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Clipify reads the comments on your published videos, compares each video with your own earlier ones, and suggests what to change next. It runs automatically when a video has new comments, or press Analyze.
          </p>
        </div>
      </div>

      {error && <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-400">{error}</div>}
      {rows === null && !error && <p className="text-xs text-muted-foreground">Loading…</p>}
      {rows && rows.length === 0 && (
        <p className="rounded-xl border border-dashed border-border p-5 text-center text-xs text-muted-foreground">
          Publish a video and its audience analysis will appear here.
        </p>
      )}

      <div className="flex flex-col gap-4">
        {rows?.map(({ video: v, insight }) => (
          <div key={v.publish_job_id} className="rounded-xl border border-border bg-card p-5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="text-sm font-semibold">{v.title}</p>
                <p className="text-xs text-muted-foreground">Topic: {v.topic} · published {formatWhen(v.when)}</p>
              </div>
              {v.external_url && (
                <a href={v.external_url} target="_blank" rel="noreferrer" className="flex shrink-0 items-center gap-1 text-xs text-primary hover:underline">
                  View live <ExternalLink size={12} />
                </a>
              )}
            </div>

            <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-1.5 text-xs">
              <span className="flex items-center gap-1.5"><Eye size={13} className="text-primary" /> {v.views ?? "—"} views</span>
              <span className="flex items-center gap-1.5"><Heart size={13} className="text-primary" /> {v.likes ?? "—"} likes</span>
              <span className="flex items-center gap-1.5"><MessageCircle size={13} className="text-primary" /> {v.comments ?? "—"} comments</span>
              {v.engagement_rate !== null && <span className="text-muted-foreground">engagement {(v.engagement_rate * 100).toFixed(1)}%</span>}
            </div>
            {v.comparison && (
              <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
                <Band label="Engagement" band={v.comparison.engagement} />
                <Band label="Views per day" band={v.comparison.speed} />
                <span className="text-[11px] text-muted-foreground">vs your median of {v.comparison.baseline_videos} other videos</span>
              </div>
            )}

            {insight ? (
              <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
                <div className="flex flex-col gap-3">
                  <SentimentBar s={insight.sentiment} />
                  {insight.themes.length > 0 && (
                    <div>
                      <p className="mb-1 text-[11px] font-medium text-muted-foreground">What commenters talk about</p>
                      <div className="flex flex-wrap gap-1.5">
                        {insight.themes.map((t) => <span key={t} className="rounded-full bg-secondary px-2 py-0.5 text-[11px]">{t}</span>)}
                      </div>
                    </div>
                  )}
                  {insight.questions.length > 0 && (
                    <div>
                      <p className="mb-1 flex items-center gap-1 text-[11px] font-medium text-muted-foreground"><HelpCircle size={11} /> What viewers ask for</p>
                      <ul className="flex flex-col gap-1">
                        {insight.questions.map((q) => <li key={q} className="text-xs">{q}</li>)}
                      </ul>
                    </div>
                  )}
                </div>
                <div>
                  <p className="mb-1 flex items-center gap-1 text-[11px] font-medium text-muted-foreground"><Lightbulb size={11} /> For your next video</p>
                  <ul className="flex flex-col gap-2">
                    {insight.suggestions.map((s) => (
                      <li key={s} className="flex items-start gap-2 text-sm">
                        <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-primary" /> {s}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            ) : (
              <p className="mt-4 text-xs text-muted-foreground">
                Not analyzed yet. This happens by itself once the video has at least 3 comments, or press Analyze now.
              </p>
            )}

            <div className="mt-4 flex flex-wrap items-center gap-3">
              <button
                onClick={() => analyze(v.publish_job_id)}
                disabled={busy === v.publish_job_id}
                className="flex items-center gap-1.5 rounded-lg border border-border px-3 py-1.5 text-xs font-medium hover:border-primary/40 hover:text-primary disabled:opacity-60"
              >
                {busy === v.publish_job_id ? <><Loader2 size={12} className="animate-spin" /> Analyzing…</> : <><RefreshCw size={12} /> {insight ? "Analyze again" : "Analyze now"}</>}
              </button>
              {insight?.analyzed_at && <span className="text-[11px] text-muted-foreground">Last analyzed {formatWhen(insight.analyzed_at)}</span>}
            </div>
            {rowError[v.publish_job_id] && (
              <div className="mt-3 rounded-lg border border-red-500/30 bg-red-500/10 p-2.5 text-xs text-red-400">{rowError[v.publish_job_id]}</div>
            )}
          </div>
        ))}
      </div>
    </section>
  );
}
