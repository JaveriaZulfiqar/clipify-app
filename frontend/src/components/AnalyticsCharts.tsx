import { useId } from "react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Eye, Heart, MessageCircle, Percent, Trophy } from "lucide-react";
import { PLATFORMS, type PlatformKey } from "@/components/PlatformBadge";

/** The platforms' own colours, so a YouTube chart is red and a Facebook chart is blue wherever it appears. */
const BRAND: Record<PlatformKey, string> = { youtube: "#FF0000", facebook: "#1877F2" };

export interface TrendPoint { at: string | null; views: number | null; likes: number | null; comments: number | null }

/** What the overview needs from one published video. */
export interface OverviewVideo {
  id: string;
  platform: string;
  title: string;
  when: string | null;
  account: string | null;
  views: number | null;
  likes: number | null;
  comments: number | null;
  engagement: number | null;
}

const num = (n: number | null | undefined) => (n === null || n === undefined ? "—" : n.toLocaleString());
const compact = (n: number) => (n >= 1000 ? Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 }).format(n) : String(n));
const day = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" }) : "");

function TooltipBox({ title, lines }: { title: string; lines: [string, string][] }) {
  return (
    <div className="max-w-[240px] rounded-lg border border-border bg-popover px-3 py-2 text-xs shadow-lg">
      <p className="mb-1 line-clamp-2 font-medium text-foreground">{title}</p>
      {lines.map(([k, v]) => (
        <p key={k} className="flex justify-between gap-4 text-muted-foreground"><span>{k}</span><span className="tabular-nums text-foreground">{v}</span></p>
      ))}
    </div>
  );
}

function Stat({ icon, label, value, color }: { icon: React.ReactNode; label: string; value: string; color: string }) {
  return (
    <div className="rounded-lg bg-background/60 px-3 py-2.5 ring-1 ring-border">
      <p className="flex items-center gap-1.5 text-[11px] text-muted-foreground"><span style={{ color }}>{icon}</span>{label}</p>
      <p className="mt-0.5 text-lg font-bold tabular-nums leading-tight">{value}</p>
    </div>
  );
}

const SHOW_BARS = 12;

/** One platform's card: its channels or Pages, the totals, and a bar for each video's views (oldest to newest). */
function PlatformCard({ platform, videos }: { platform: PlatformKey; videos: OverviewVideo[] }) {
  const p = PLATFORMS[platform];
  const color = BRAND[platform];
  const Icon = p.Icon;
  const accounts = [...new Set(videos.map((v) => v.account).filter(Boolean))] as string[];
  const sum = (k: "views" | "likes" | "comments") => videos.reduce((t, v) => t + (v[k] ?? 0), 0);
  const rates = videos.map((v) => v.engagement).filter((r): r is number => r !== null);
  const avg = rates.length ? rates.reduce((a, b) => a + b, 0) / rates.length : null;
  const best = [...videos].sort((a, b) => (b.views ?? 0) - (a.views ?? 0))[0];
  const data = [...videos].sort((a, b) => (a.when ?? "").localeCompare(b.when ?? "")).slice(-SHOW_BARS)
    .map((v) => ({ ...v, label: day(v.when), value: v.views ?? 0 }));
  const word = platform === "youtube" ? "Short" : "Reel";

  return (
    <div className="overflow-hidden rounded-2xl border border-border bg-card">
      <div className="flex items-center gap-3 px-5 py-3.5 text-white" style={{ background: color }}>
        <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-white/20"><Icon size={19} /></span>
        <div className="min-w-0">
          <p className="text-sm font-bold">{p.short}</p>
          <p className="truncate text-xs opacity-90">{accounts.length ? accounts.join(" · ") : "Nothing published here yet"}</p>
        </div>
        <span className="ml-auto shrink-0 whitespace-nowrap rounded-full bg-white/20 px-2.5 py-0.5 text-xs font-semibold">
          {videos.length} {word}{videos.length === 1 ? "" : "s"}
        </span>
      </div>

      {videos.length === 0 ? (
        <p className="px-5 py-10 text-center text-sm text-muted-foreground">No {p.short} {word}s published yet. Publish one and its numbers appear here.</p>
      ) : (
        <div className="p-5" style={{ background: `linear-gradient(180deg, ${color}0d, transparent 60%)` }}>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Stat icon={<Eye size={12} />} label="Views" value={num(sum("views"))} color={color} />
            <Stat icon={<Heart size={12} />} label="Likes" value={num(sum("likes"))} color={color} />
            <Stat icon={<MessageCircle size={12} />} label="Comments" value={num(sum("comments"))} color={color} />
            <Stat icon={<Percent size={12} />} label="Engagement" value={avg === null ? "—" : `${(avg * 100).toFixed(1)}%`} color={color} />
          </div>

          <p className="mb-1 mt-5 text-[11px] font-medium text-muted-foreground">
            Views per {word}{videos.length > SHOW_BARS ? ` (last ${SHOW_BARS})` : ""}
          </p>
          <div className="h-44 w-full">
            <ResponsiveContainer>
              <BarChart data={data} margin={{ top: 6, right: 4, left: 0, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke="hsl(var(--border))" strokeDasharray="3 3" />
                <XAxis dataKey="label" tickLine={false} axisLine={false} fontSize={11} stroke="hsl(var(--muted-foreground))" interval="preserveStartEnd" />
                <YAxis tickLine={false} axisLine={false} fontSize={11} stroke="hsl(var(--muted-foreground))" allowDecimals={false} tickFormatter={compact} width={38} />
                <Tooltip cursor={{ fill: `${color}14` }}
                  content={({ active, payload }) => {
                    const v = active && payload?.[0]?.payload as (OverviewVideo & { label: string }) | undefined;
                    return v ? <TooltipBox title={v.title} lines={[["Views", num(v.views)], ["Likes", num(v.likes)], ["Comments", num(v.comments)], ["Published", v.label]]} /> : null;
                  }} />
                <Bar dataKey="value" fill={color} radius={[6, 6, 0, 0]} maxBarSize={36} />
              </BarChart>
            </ResponsiveContainer>
          </div>

          {best && (best.views ?? 0) > 0 && (
            <p className="mt-3 flex items-center gap-1.5 text-xs text-muted-foreground">
              <Trophy size={13} style={{ color }} /> Most watched: <span className="truncate font-medium text-foreground">{best.title}</span>
              <span className="shrink-0 tabular-nums">· {num(best.views)} views</span>
            </p>
          )}
        </div>
      )}
    </div>
  );
}

/** YouTube and Facebook side by side, each in its own colours with its own chart. They are never added together: each counts views its own way. */
export function PlatformOverview({ videos, onlyUsed = false }: { videos: OverviewVideo[]; onlyUsed?: boolean }) {
  const of = (k: PlatformKey) => videos.filter((v) => v.platform === k);
  // With one channel or Page chosen, the other platform's empty card says nothing.
  const shown = (["youtube", "facebook"] as const).filter((k) => !onlyUsed || of(k).length > 0);
  return (
    <div className={`grid grid-cols-1 gap-4 ${shown.length > 1 ? "xl:grid-cols-2" : ""}`}>
      {shown.map((k) => <PlatformCard key={k} platform={k} videos={of(k)} />)}
    </div>
  );
}

/** A small views-over-time line for one video on one platform. */
export function ViewsTrend({ points, platform }: { points: TrendPoint[]; platform: string }) {
  const id = useId().replace(/:/g, "");
  const color = BRAND[platform as PlatformKey] ?? "hsl(var(--primary))";
  if (points.length < 2) {
    return <p className="text-[11px] text-muted-foreground">The views line appears after the next hourly check of the numbers.</p>;
  }
  const data = points.map((p) => ({ ...p, v: p.views ?? 0, label: p.at ? new Date(p.at).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit" }) : "" }));
  return (
    <div>
      <p className="mb-1 text-[11px] font-medium text-muted-foreground">Views over time</p>
      <div className="h-24 w-full">
        <ResponsiveContainer>
          <AreaChart data={data} margin={{ top: 4, right: 2, left: 2, bottom: 0 }}>
            <defs>
              <linearGradient id={`fill-${id}`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={color} stopOpacity={0.35} />
                <stop offset="100%" stopColor={color} stopOpacity={0} />
              </linearGradient>
            </defs>
            <XAxis dataKey="label" hide />
            <YAxis hide domain={[0, "dataMax"]} />
            <Tooltip content={({ active, payload }) => {
              const d = active && payload?.[0]?.payload as (typeof data)[number] | undefined;
              return d ? <TooltipBox title={d.label} lines={[["Views", num(d.views)], ["Likes", num(d.likes)], ["Comments", num(d.comments)]]} /> : null;
            }} />
            <Area type="monotone" dataKey="v" stroke={color} strokeWidth={2} fill={`url(#fill-${id})`} dot={false} activeDot={{ r: 3 }} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

/** The same video on the two platforms as paired bars: red for YouTube, blue for Facebook, longer bar = more. */
export function PairedBars({ lines }: { lines: { label: string; yt: number | null; fb: number | null; show: (n: number | null) => string }[] }) {
  return (
    <div className="flex flex-col gap-3">
      {lines.map((l) => {
        const max = Math.max(l.yt ?? 0, l.fb ?? 0);
        const w = (n: number | null) => (max > 0 && n ? `${Math.max(4, (n / max) * 100)}%` : "0%");
        return (
          <div key={l.label} className="grid grid-cols-[88px_1fr] items-center gap-3 text-xs">
            <span className="text-muted-foreground">{l.label}</span>
            <div className="flex flex-col gap-1">
              {([["youtube", l.yt], ["facebook", l.fb]] as const).map(([k, n]) => (
                <div key={k} className="flex items-center gap-2">
                  <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-secondary">
                    <div className="h-full rounded-full transition-all duration-500" style={{ width: w(n), background: BRAND[k] }} />
                  </div>
                  <span className="w-14 text-right font-medium tabular-nums">{l.show(n)}</span>
                </div>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}
