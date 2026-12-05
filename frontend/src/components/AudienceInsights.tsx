import { useEffect, useState } from "react";
import { ArrowDown, ArrowRight, ArrowUp, ExternalLink, Eye, Heart, HelpCircle, Lightbulb, Loader2, MessageCircle, RefreshCw, Sparkles } from "lucide-react";
import { apiFetch } from "@/lib/apiClient";
import { formatWhen, type HistoryItem } from "@/components/PreviousVideos";
import { PlatformBadge, platformOf } from "@/components/PlatformBadge";
import { AccountName, ReuseButton } from "@/components/ReuseButton";
import { MakeNext } from "@/components/MakeNext";
import { PairedBars, PlatformOverview, ViewsTrend, type TrendPoint } from "@/components/AnalyticsCharts";

interface Comparison {
  engagement: "above" | "similar" | "below" | null;
  speed: "above" | "similar" | "below" | null;
  baseline_videos: number;
}
interface Insight {
  analyzed_at: string | null;
  comments_analyzed: number;
  sentiment: { positive: number; neutral: number; negative: number };
  languages?: Record<string, number>;
  unread?: number;
  themes: string[];
  questions: string[];
  suggestions: string[];
}
export interface Row {
  video: HistoryItem & { engagement_rate: number | null; views_per_day: number | null; comparison: Comparison | null };
  insight: Insight | null;
  trend?: TrendPoint[];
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

const LANGUAGE_NAMES: Record<string, string> = {
  en: "English", ur: "Urdu", roman_ur: "Roman Urdu", hi: "Hindi", pa: "Punjabi", ar: "Arabic", mixed: "Mixed languages", other: "Other", emoji: "Emoji only",
};

/** What languages the read comments were in (Urdu script, Roman Urdu = Urdu in English letters, English...), and how many could not be read. */
function Languages({ languages, unread }: { languages?: Record<string, number>; unread?: number }) {
  const entries = Object.entries(languages ?? {});
  if (entries.length === 0 && !unread) return null;
  return (
    <div>
      <p className="mb-1 text-[11px] font-medium text-muted-foreground">Languages read</p>
      <div className="flex flex-wrap gap-1.5">
        {entries.map(([k, n]) => (
          <span key={k} className="rounded-full border border-border px-2 py-0.5 text-[11px]">{LANGUAGE_NAMES[k] ?? k} · {n}</span>
        ))}
      </div>
      {!!unread && <p className="mt-1 text-[11px] text-amber-500">{unread} comment{unread === 1 ? "" : "s"} could not be read this time. Press Analyze again.</p>}
    </div>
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


interface Group { projectId: string; title: string; topic: string; when: string | null; rows: Row[] }

/** Both platforms of one video are shown together: the rows of a project become one group, YouTube first, newest group first. */
export function groupByVideo(rows: Row[]): Group[] {
  const map = new Map<string, Group>();
  for (const r of rows) {
    const key = r.video.project_id;
    const g = map.get(key) ?? { projectId: key, title: r.video.title, topic: r.video.topic, when: r.video.when, rows: [] };
    g.rows.push(r);
    map.set(key, g);
  }
  const order = (p: string) => (p === "youtube" ? 0 : p === "facebook" ? 1 : 2);
  return [...map.values()].map((g) => ({ ...g, rows: [...g.rows].sort((a, b) => order(a.video.platform) - order(b.video.platform)) }));
}

const fmt = (n: number | null | undefined) => (n === null || n === undefined ? "—" : n.toLocaleString());
const pct = (n: number | null | undefined) => (n === null || n === undefined ? "—" : `${(n * 100).toFixed(1)}%`);

/** The same video on both platforms as paired bars. Raw views are not like for like, and it says so. */
function HeadToHead({ rows }: { rows: Row[] }) {
  const yt = rows.find((r) => r.video.platform === "youtube")?.video;
  const fb = rows.find((r) => r.video.platform === "facebook")?.video;
  if (!yt || !fb) return null;
  return (
    <div className="mt-4 rounded-xl border border-border bg-background/60 p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs font-semibold">Same video, two platforms</p>
        <span className="flex gap-1.5"><PlatformBadge platform="youtube" long={false} /><PlatformBadge platform="facebook" long={false} /></span>
      </div>
      <PairedBars lines={[
        { label: "Views", yt: yt.views, fb: fb.views, show: fmt },
        { label: "Likes", yt: yt.likes, fb: fb.likes, show: fmt },
        { label: "Comments", yt: yt.comments, fb: fb.comments, show: fmt },
        { label: "Engagement", yt: yt.engagement_rate, fb: fb.engagement_rate, show: pct },
      ]} />
      <p className="mt-3 text-[11px] text-muted-foreground">
        Each platform counts views its own way, so engagement (likes and comments per view) is the fairer comparison.
      </p>
    </div>
  );
}

/** The topic in two lines at most; older videos saved a whole web page here. */
function Topic({ text, title }: { text: string; title: string }) {
  const [more, setMore] = useState(false);
  if (!text || text.trim() === title.trim()) return null;
  return (
    <p className="mt-1 max-w-3xl text-xs text-muted-foreground">
      <span className={more ? "" : "line-clamp-2"}>{text}</span>
      {text.length > 160 && (
        <button type="button" onClick={() => setMore((m) => !m)} className="text-[11px] font-medium text-primary hover:underline">
          {more ? "Show less" : "Show more"}
        </button>
      )}
    </p>
  );
}

function VideoGroup({ group, busy, rowError, onAnalyze }: { group: Group; busy: string | null; rowError: Record<string, string>; onAnalyze: (id: string) => void }) {
  const both = group.rows.length > 1;
  return (
    <div className="rounded-2xl border border-border bg-card p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className="text-base font-semibold leading-snug">{group.title}</p>
          <p className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
            {group.rows.map((r) => <PlatformBadge key={r.video.publish_job_id} platform={r.video.platform} long={false} />)}
            <span>Published {formatWhen(group.when)}</span>
          </p>
          <Topic text={group.topic} title={group.title} />
        </div>
        <ReuseButton projectId={group.projectId} platform={group.rows[0]?.video.platform} />
      </div>
      <HeadToHead rows={group.rows} />
      <div className={`mt-4 grid grid-cols-1 gap-4 ${both ? "lg:grid-cols-2" : ""}`}>
        {group.rows.map((r) => (
          <PlatformPanel key={r.video.publish_job_id} row={r} busy={busy === r.video.publish_job_id} error={rowError[r.video.publish_job_id]} onAnalyze={onAnalyze} />
        ))}
      </div>
    </div>
  );
}

function PlatformPanel({ row, busy, error, onAnalyze }: { row: Row; busy: boolean; error?: string; onAnalyze: (id: string) => void }) {
  const { video: v, insight } = row;
  const p = platformOf(v.platform);
  return (
    <div className={`rounded-xl border border-border border-t-4 p-4 ${p?.edge ?? ""}`}>
      <div className="flex items-center justify-between gap-2">
        <span className="flex min-w-0 items-center gap-1.5"><PlatformBadge platform={v.platform} /><AccountName name={v.account_name} /></span>
        {v.external_url && (
          <a href={v.external_url} target="_blank" rel="noreferrer" className="flex shrink-0 items-center gap-1 text-xs text-primary hover:underline">
            View on {p?.short ?? v.platform} <ExternalLink size={12} />
          </a>
        )}
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-1.5 text-xs">
        <span className="flex items-center gap-1.5"><Eye size={13} className={p?.text ?? "text-primary"} /> {fmt(v.views)} views</span>
        <span className="flex items-center gap-1.5"><Heart size={13} className={p?.text ?? "text-primary"} /> {fmt(v.likes)} likes</span>
        <span className="flex items-center gap-1.5"><MessageCircle size={13} className={p?.text ?? "text-primary"} /> {fmt(v.comments)} comments</span>
        {v.engagement_rate !== null && <span className="text-muted-foreground">engagement {(v.engagement_rate * 100).toFixed(1)}%</span>}
      </div>
      <div className="mt-3"><ViewsTrend points={row.trend ?? []} platform={v.platform} /></div>
      {v.comparison ? (
        <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
          <Band label="Engagement" band={v.comparison.engagement} />
          <Band label="Views per day" band={v.comparison.speed} />
          <span className="text-[11px] text-muted-foreground">vs your median of {v.comparison.baseline_videos} other {p?.short ?? v.platform} videos</span>
        </div>
      ) : (
        <p className="mt-2 text-[11px] text-muted-foreground">Nothing to compare with yet: this is your first {p?.short ?? v.platform} video with numbers. Platforms are never compared with each other here.</p>
      )}

      {insight ? (
        <div className="mt-4 flex flex-col gap-3">
          <SentimentBar s={insight.sentiment} />
          <Languages languages={insight.languages} unread={insight.unread} />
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
                {insight.questions.map((q) => (
                  <li key={q} className="flex items-start justify-between gap-2 text-xs">
                    <span>{q}</span>
                    <MakeNext label="Make this next" topic={q} platform={v.platform}
                      notes={`Viewers of my video "${v.title}" asked for this: "${q}". Answer it directly in the first seconds.`} />
                  </li>
                ))}
              </ul>
            </div>
          )}
          <div>
            <p className="mb-1 flex items-center gap-1 text-[11px] font-medium text-muted-foreground"><Lightbulb size={11} /> For your next {p?.short ?? ""} video</p>
            <ul className="flex flex-col gap-2">
              {insight.suggestions.map((s) => (
                <li key={s} className="flex items-start gap-2 text-sm"><span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-primary" /> {s}</li>
              ))}
            </ul>
            {insight.suggestions.length > 0 && (
              <div className="mt-2">
                <MakeNext label="Make the next video with these tips" topic={v.topic || v.title} platform={v.platform}
                  notes={`Lessons from my earlier video "${v.title}":\n- ${insight.suggestions.join("\n- ")}`} />
              </div>
            )}
          </div>
        </div>
      ) : (
        <p className="mt-4 text-xs text-muted-foreground">Not analyzed yet. This happens by itself once the video has at least 3 comments, or press Analyze now.</p>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button
          onClick={() => onAnalyze(v.publish_job_id)}
          disabled={busy}
          className="flex items-center gap-1.5 rounded-lg border border-border px-3 py-1.5 text-xs font-medium hover:border-primary/40 hover:text-primary disabled:opacity-60"
        >
          {busy ? <><Loader2 size={12} className="animate-spin" /> Analyzing…</> : <><RefreshCw size={12} /> {insight ? "Analyze again" : "Analyze now"}</>}
        </button>
        {insight?.analyzed_at && <span className="text-[11px] text-muted-foreground">Last analyzed {formatWhen(insight.analyzed_at)} · {insight.comments_analyzed} comments read</span>}
        {insight && <span className="basis-full text-[11px] text-muted-foreground">Each comment is read once and remembered, so the same comments always give the same analysis. It changes when new comments arrive.</span>}
      </div>
      {error && <div className="mt-3 rounded-lg border border-red-500/30 bg-red-500/10 p-2.5 text-xs text-red-400">{error}</div>}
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

  // With several channels/Pages connected, each one's videos can be looked at on their own (they have different audiences).
  const [account, setAccount] = useState("all");
  const accounts = [...new Map((rows ?? []).filter((r) => r.video.account_id).map((r) => [r.video.account_id as string,
    { id: r.video.account_id as string, name: r.video.account_name ?? "Disconnected account", platform: r.video.platform }])).values()];
  const shownRows = (rows ?? []).filter((r) => account === "all" || r.video.account_id === account);
  const groups = groupByVideo(shownRows);

  return (
    <section className="mb-6">
      <div className="mb-3 flex items-start gap-3">
        <div className="rounded-lg bg-primary/10 p-2 text-primary"><Sparkles size={16} /></div>
        <div>
          <h2 className="text-sm font-semibold">Audience insights</h2>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Clipify reads the comments on your published videos, compares each video with your own earlier ones on the same channel or Page, and suggests what to change next. It runs automatically when a video has new comments, or press Analyze.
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

      {accounts.length > 1 && (
        <div className="mb-3 flex flex-wrap items-center gap-1.5" role="group" aria-label="Show videos from">
          <span className="text-xs text-muted-foreground">Show:</span>
          {[{ id: "all", name: "All accounts", platform: "" }, ...accounts].map((a) => (
            <button key={a.id} onClick={() => setAccount(a.id)}
              aria-pressed={account === a.id}
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${account === a.id ? "opt opt-on" : "opt"}`}>
              {a.platform && <PlatformBadge platform={a.platform} long={false} />} {a.name}
            </button>
          ))}
        </div>
      )}
      {shownRows.length > 0 && (
        <div className="mb-6">
          <PlatformOverview onlyUsed={account !== "all"} videos={shownRows.map((r) => ({
            id: r.video.publish_job_id, platform: r.video.platform, title: r.video.title, when: r.video.when, account: r.video.account_name ?? null,
            views: r.video.views, likes: r.video.likes, comments: r.video.comments, engagement: r.video.engagement_rate,
          }))} />
        </div>
      )}
      {groups.length > 0 && <h3 className="mb-3 text-sm font-semibold">Video by video</h3>}
      <div className="flex flex-col gap-5">
        {groups.length === 0 && rows && rows.length > 0 && <p className="text-xs text-muted-foreground">No videos from this account yet.</p>}
        {groups.map((g) => (
          <VideoGroup key={g.projectId} group={g} busy={busy} rowError={rowError} onAnalyze={analyze} />
        ))}
      </div>
    </section>
  );
}
