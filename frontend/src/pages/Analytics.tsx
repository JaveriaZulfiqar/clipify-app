import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AreaChart, Area, XAxis, YAxis, CartesianGrid, ResponsiveContainer } from "recharts";
import { BarChart3, Eye, Heart, MessageCircle, Loader2, FolderOpen, ExternalLink, Sparkles } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart";
import { apiFetch } from "@/lib/apiClient";
import { getCurrentProject } from "@/lib/projectStore";

const cardClass = "rounded-xl border border-border bg-card p-6";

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

  useEffect(() => {
    if (!project?.projectId) { setLoading(false); return; }
    apiFetch<PublishedVideoStats[]>(`/analytics/project/${project.projectId}`)
      .then(setStats)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Could not load analytics"))
      .finally(() => setLoading(false));
  }, [project?.projectId]);

  return (
    <DashboardLayout>
      <div className="mx-auto max-w-4xl px-6 py-8">
        <div className="relative overflow-hidden mb-8">
          <div className="absolute -top-4 -left-4 w-24 h-24 bg-primary/20 rounded-full blur-2xl" />
          <h1 className="relative text-3xl font-bold bg-gradient-to-r from-primary to-emerald-300 bg-clip-text text-transparent">
            Analytics
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            Performance for this project's published videos — refreshed hourly.
          </p>
        </div>

        {!project?.projectId && (
          <div className="mb-6 rounded-lg border border-primary/30 bg-primary/5 p-4 text-sm text-foreground flex items-center gap-3">
            <FolderOpen size={16} className="text-primary shrink-0" />
            No project selected. <Link to="/projects" className="text-primary hover:underline ml-1">Open one</Link> first.
          </div>
        )}

        {error && (
          <div className="mb-6 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">{error}</div>
        )}

        {loading && (
          <div className="flex items-center gap-2 text-sm text-muted-foreground py-12 justify-center">
            <Loader2 size={16} className="animate-spin" /> Loading analytics…
          </div>
        )}

        {!loading && project?.projectId && stats.length === 0 && !error && (
          <div className="rounded-xl border border-dashed border-border p-12 text-center text-sm text-muted-foreground">
            Nothing published from this project yet. <Link to="/publish" className="text-primary hover:underline">Publish a video</Link> to start collecting stats.
          </div>
        )}

        <div className="flex flex-col gap-6">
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

        <div className={`${cardClass} mt-6 flex items-start gap-3`}>
          <div className="rounded-lg bg-primary/10 p-2 text-primary shrink-0"><Sparkles size={16} /></div>
          <div>
            <p className="text-sm font-medium">Hook strength scoring</p>
            <p className="text-xs text-muted-foreground mt-1">
              Available from the Script Engine — generate a script, then score any of its hook options against how likely it is to stop a scroll.
            </p>
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
};

export default Analytics;
