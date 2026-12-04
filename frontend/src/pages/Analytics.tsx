import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AreaChart, Area, XAxis, YAxis, CartesianGrid, ResponsiveContainer } from "recharts";
import { BarChart3, Eye, Heart, MessageCircle, FolderOpen, ExternalLink, Sparkles, Loader2, Lightbulb } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState } from "@/components/EmptyState";
import { AudienceInsights } from "@/components/AudienceInsights";
import { PredictionCheck } from "@/components/PredictionCheck";
import { Skeleton } from "@/components/ui/skeleton";
import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart";
import { apiFetch } from "@/lib/apiClient";
import { getCurrentProject } from "@/lib/projectStore";

const cardClass = "rounded-xl border border-border bg-card p-5";

interface MetricsPoint {
  views: number | null;
  likes: number | null;
  comments: number | null;
  shares: number | null;
  watch_time_seconds: number | null;
  polled_at: string;
}

interface PublishedVideoStats {
  publish_job_id: string;
  platform: string;
  title: string | null;
  external_url: string | null;
  published_at: string | null;
  latest: MetricsPoint | null;
  history: MetricsPoint[];
}

const chartConfig: ChartConfig = {
  views: { label: "Views", color: "hsl(var(--primary))" },
};

const statTile = (icon: React.ReactNode, label: string, value: number | null | undefined) => (
  <div className="flex items-center gap-3">
    <div className="rounded-lg bg-primary/10 p-2 text-primary">{icon}</div>
    <div>
      <p className="text-lg font-semibold tabular-nums">{value ?? "—"}</p>
      <p className="text-xs text-muted-foreground">{label}</p>
    </div>
  </div>
);

const Analytics = () => {
  const project = getCurrentProject();
  const [stats, setStats] = useState<PublishedVideoStats[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [suggestions, setSuggestions] = useState<string[] | null>(null);
  const [suggestionsBasedOn, setSuggestionsBasedOn] = useState("");
  const [suggestionsLoading, setSuggestionsLoading] = useState(false);
  const [suggestionsError, setSuggestionsError] = useState("");

  useEffect(() => {
    if (!project?.projectId) { setLoading(false); return; }
    apiFetch<PublishedVideoStats[]>(`/analytics/project/${project.projectId}`)
      .then(setStats)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Could not load analytics"))
      .finally(() => setLoading(false));
  }, [project?.projectId]);

  const loadSuggestions = () => {
    if (!project?.projectId) return;
    setSuggestionsLoading(true);
    setSuggestionsError("");
    apiFetch<{ suggestions: string[]; based_on: string }>(`/analytics/project/${project.projectId}/suggestions`)
      .then((res) => { setSuggestions(res.suggestions); setSuggestionsBasedOn(res.based_on); })
      .catch((e: unknown) => setSuggestionsError(e instanceof Error ? e.message : "Could not generate suggestions"))
      .finally(() => setSuggestionsLoading(false));
  };

  return (
    <DashboardLayout>
      <div className="flex h-full flex-col">
        <PageHeader
          icon={BarChart3}
          title="Analytics"
          subtitle="Audience insights across your videos, and performance for this project — refreshed hourly"
        />

        <div className="flex-1 overflow-y-auto px-6 py-5 animate-in fade-in slide-in-from-bottom-1 duration-300">
        <AudienceInsights />
        <PredictionCheck />

        {!project?.projectId && (
          <div className="mb-4 rounded-lg border border-primary/30 bg-primary/5 p-3.5 text-sm text-foreground flex items-center gap-3">
            <FolderOpen size={16} className="text-primary shrink-0" />
            <span>No project selected. <Link to="/projects" className="text-primary hover:underline ml-1">Open one</Link> first.</span>
          </div>
        )}

        {error && (
          <div className="mb-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">{error}</div>
        )}

        {loading && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {[0, 1].map((i) => <Skeleton key={i} className="h-56 w-full rounded-xl" />)}
          </div>
        )}

        {!loading && project?.projectId && stats.length === 0 && !error && (
          <EmptyState
            icon={BarChart3}
            title="Nothing published from this project yet"
            description="Publish a video to start collecting stats."
            action={<Link to="/publish" className="text-xs font-medium text-primary hover:underline">Go to Publish →</Link>}
          />
        )}

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {stats.map((s) => (
            <div key={s.publish_job_id} className={`${cardClass} border-t-2 border-t-primary/50`}>
              <div className="flex items-center justify-between mb-5">
                <div>
                  <p className="text-sm font-semibold">{s.title ?? "Untitled"}</p>
                  <p className="text-xs text-muted-foreground capitalize mt-0.5">
                    {s.platform} · published {s.published_at ? new Date(s.published_at).toLocaleDateString() : "—"}
                  </p>
                </div>
                {s.external_url && (
                  <a href={s.external_url} target="_blank" rel="noreferrer" className="flex items-center gap-1.5 text-xs text-primary hover:underline">
                    View live <ExternalLink size={12} />
                  </a>
                )}
              </div>

              <div className="grid grid-cols-3 gap-4 mb-5">
                {statTile(<Eye size={16} />, "Views", s.latest?.views)}
                {statTile(<Heart size={16} />, "Likes", s.latest?.likes)}
                {statTile(<MessageCircle size={16} />, "Comments", s.latest?.comments)}
              </div>

              {s.history.length > 1 ? (
                <ChartContainer config={chartConfig} className="h-40 w-full">
                  <ResponsiveContainer>
                    <AreaChart data={s.history.map((h) => ({ ...h, date: new Date(h.polled_at).toLocaleDateString() }))}>
                      <defs>
                        <linearGradient id="viewsFill" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="var(--color-views)" stopOpacity={0.35} />
                          <stop offset="95%" stopColor="var(--color-views)" stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid vertical={false} strokeOpacity={0.15} />
                      <XAxis dataKey="date" tickLine={false} axisLine={false} fontSize={11} />
                      <YAxis tickLine={false} axisLine={false} fontSize={11} width={32} />
                      <ChartTooltip content={<ChartTooltipContent />} />
                      <Area type="monotone" dataKey="views" stroke="var(--color-views)" fill="url(#viewsFill)" strokeWidth={2} />
                    </AreaChart>
                  </ResponsiveContainer>
                </ChartContainer>
              ) : (
                <p className="text-xs text-muted-foreground flex items-center gap-2">
                  <BarChart3 size={13} /> Not enough data points for a trend yet — check back after the next hourly poll.
                </p>
              )}
            </div>
          ))}
        </div>

        {stats.length > 0 && (
          <div className={`${cardClass} mt-4`}>
            <div className="flex items-center justify-between gap-3 mb-1">
              <div className="flex items-start gap-3">
                <div className="rounded-lg bg-primary/10 p-2 text-primary shrink-0"><Lightbulb size={16} /></div>
                <div>
                  <p className="text-sm font-medium">Improve your next video</p>
                  <p className="text-xs text-muted-foreground mt-1">
                    AI suggestions based on your view/engagement trend and real viewer comments on your most recent published video.
                  </p>
                </div>
              </div>
              <button
                onClick={loadSuggestions}
                disabled={suggestionsLoading}
                className="shrink-0 flex items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all disabled:opacity-50"
              >
                {suggestionsLoading ? <><Loader2 size={12} className="animate-spin" /> Analyzing…</> : <><Sparkles size={12} /> Get suggestions</>}
              </button>
            </div>

            {suggestionsError && (
              <div className="mt-3 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-400">{suggestionsError}</div>
            )}

            {suggestions && (
              <div className="mt-3 pl-11">
                <ul className="flex flex-col gap-2">
                  {suggestions.map((s, i) => (
                    <li key={i} className="flex items-start gap-2 text-sm text-foreground">
                      <span className="mt-1.5 h-1.5 w-1.5 rounded-full bg-primary shrink-0" />
                      {s}
                    </li>
                  ))}
                </ul>
                {suggestionsBasedOn && (
                  <p className="text-[11px] text-muted-foreground mt-3">Based on: {suggestionsBasedOn}</p>
                )}
              </div>
            )}
          </div>
        )}

        <div className={`${cardClass} mt-4 flex items-start gap-3`}>
          <div className="rounded-lg bg-primary/10 p-2 text-primary shrink-0"><Sparkles size={16} /></div>
          <div>
            <p className="text-sm font-medium">Hook strength scoring</p>
            <p className="text-xs text-muted-foreground mt-1">
              Available from the Script Engine — generate a script, then score any of its hook options against how likely it is to stop a scroll.
            </p>
          </div>
        </div>
        </div>
      </div>
    </DashboardLayout>
  );
};

export default Analytics;
