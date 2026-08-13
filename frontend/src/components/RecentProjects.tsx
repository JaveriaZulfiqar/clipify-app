import { useState } from "react";
import { Link } from "react-router-dom";
import { History, ArrowRight, FolderOpen, Workflow } from "lucide-react";
import { cn } from "@/lib/utils";

export interface ProjectSummary {
  id: string;
  title: string;
  platform: string;
  updated_at: string;
  job_id: string | null;
  current_stage: string | null;
  status: string | null;
}

const tabs = ["All", "In Progress", "Complete", "Failed"] as const;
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

  const filtered = projects.filter((p) => active === "All" || tabForStatus(p.status) === active);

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
        <p className="text-sm text-muted-foreground text-center py-12">Loading projects…</p>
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

                <div className="flex items-center gap-2">
                  <span className={cn("inline-flex items-center rounded-md px-2 py-0.5 text-[10px] font-medium", statusBadge[tab])}>
                    {tab}
                  </span>
                  {p.current_stage && (
                    <span className="inline-flex items-center rounded-md bg-secondary px-2 py-0.5 text-[10px] font-medium text-muted-foreground">
                      {p.current_stage}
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
            <div className="col-span-full rounded-xl border border-dashed border-border p-12 text-center text-sm text-muted-foreground">
              No projects in {active}.
            </div>
          )}
        </div>
      )}
    </section>
  );
}
