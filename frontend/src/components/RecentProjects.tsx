import { useState } from "react";
import { Link } from "react-router-dom";
import { History, ArrowRight, FolderOpen, Workflow, Send } from "lucide-react";
import { cn } from "@/lib/utils";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/EmptyState";

export interface ProjectSummary {
  id: string;
  title: string;
  platform: string;
  updated_at: string;
  job_id: string | null;
  current_stage: string | null;
  status: string | null;
  has_script: boolean;
  has_voice: boolean;
  has_video: boolean;
  published_platforms: string[];
}

const tabs = ["All", "Published", "In Progress", "Complete", "Failed"] as const;
type Tab = typeof tabs[number];

function tabForStatus(status: string | null): Tab {
  if (status === "complete") return "Complete";
  if (status === "failed") return "Failed";
  return "In Progress";
}

const statusBadge: Record<Tab, string> = {
  All: "",
  "In Progress": "bg-status-warning/15 text-status-warning",
  Complete: "bg-primary/15 text-primary",
  Failed: "bg-red-500/15 text-red-400",
  Published: "bg-primary/15 text-primary",
};

const platformLabel: Record<string, string> = {
  youtube: "YouTube Shorts",
  facebook: "Facebook Reels",
};

interface RecentProjectsProps {
  projects: ProjectSummary[];
  loading?: boolean;
}

export function RecentProjects({ projects, loading }: RecentProjectsProps) {
  const [active, setActive] = useState<Tab>("All");

  const filtered = projects.filter((p) => {
    if (active === "All") return true;
    if (active === "Published") return p.published_platforms.length > 0;
    return tabForStatus(p.status) === active;
  });

  return (
    <section>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">Recent Projects</h2>

        <div className="flex items-center gap-1 rounded-lg border border-border bg-card p-1">
          {tabs.map((t) => (
            <button
              key={t}
              onClick={() => setActive(t)}
              className={cn(
                "px-3 py-1.5 text-xs font-medium rounded-md transition-colors",
                active === t
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:text-foreground"
              )}
            >
              {t}
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-32 w-full rounded-xl" />)}
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {filtered.map((p) => {
            const tab = tabForStatus(p.status);
            return (
              <div
                key={p.id}
                className="group rounded-xl border border-border bg-card overflow-hidden hover:border-primary/40 transition-colors p-4 flex flex-col gap-3"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h3 className="text-sm font-medium truncate">{p.title}</h3>
                    <p className="text-xs text-muted-foreground mt-1">
                      {platformLabel[p.platform] ?? p.platform} · {new Date(p.updated_at).toLocaleDateString()}
                    </p>
                  </div>
                  <FolderOpen className="h-4 w-4 text-muted-foreground shrink-0" />
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <span className={cn("inline-flex items-center rounded-md px-2 py-0.5 text-[10px] font-medium", statusBadge[tab])}>
                    {tab}
                  </span>
                  {p.current_stage && (
                    <span className="inline-flex items-center rounded-md bg-secondary px-2 py-0.5 text-[10px] font-medium text-muted-foreground">
                      {p.current_stage}
                    </span>
                  )}
                  {p.published_platforms.length > 0 && (
                    <span className="inline-flex items-center gap-1 rounded-md bg-accent-2/15 text-accent-2 px-2 py-0.5 text-[10px] font-medium">
                      <Send size={9} /> Published{p.published_platforms.length > 1 ? ` (${p.published_platforms.length})` : ""}
                    </span>
                  )}
                </div>

                <div className="mt-1 flex items-center justify-between gap-2">
                  <Link
                    to={`/pipeline/${p.id}`}
                    className="flex items-center gap-1.5 text-xs font-medium text-primary group-hover:gap-2.5 transition-all"
                  >
                    <Workflow size={12} /> Continue pipeline <ArrowRight size={12} />
                  </Link>
                  <Link
                    to={`/projects/${p.id}/versions`}
                    className="flex items-center gap-1 text-xs font-medium text-muted-foreground hover:text-foreground transition-colors"
                  >
                    <History size={12} /> Versions
                  </Link>
                </div>
              </div>
            );
          })}

          {filtered.length === 0 && (
            <div className="col-span-full">
              <EmptyState icon={FolderOpen} title={`No projects in ${active}`} />
            </div>
          )}
        </div>
      )}
    </section>
  );
}
