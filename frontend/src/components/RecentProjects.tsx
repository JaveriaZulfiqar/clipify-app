import { useState } from "react";
import { Play, MoreHorizontal, Clock } from "lucide-react";
import { cn } from "@/lib/utils";

type ProjectStatus = "Published" | "Drafts" | "Rendering";

interface Project {
  id: string;
  title: string;
  status: ProjectStatus;
  duration: string;
  updated: string;
  thumb: string; // gradient hue
}

const projects: Project[] = [
  { id: "1", title: "Summer launch teaser", status: "Published", duration: "00:42", updated: "2h ago", thumb: "from-emerald-500/40 to-green-700/40" },
  { id: "2", title: "Podcast highlight #12", status: "Drafts", duration: "01:15", updated: "5h ago", thumb: "from-teal-500/40 to-emerald-800/40" },
  { id: "3", title: "Product walkthrough", status: "Rendering", duration: "02:08", updated: "Just now", thumb: "from-lime-500/30 to-green-700/40" },
  { id: "4", title: "Customer testimonial", status: "Published", duration: "00:58", updated: "1d ago", thumb: "from-emerald-600/40 to-teal-800/40" },
  { id: "5", title: "Behind the scenes", status: "Drafts", duration: "00:35", updated: "2d ago", thumb: "from-green-500/30 to-emerald-900/40" },
  { id: "6", title: "Tutorial: AI clips", status: "Published", duration: "03:22", updated: "3d ago", thumb: "from-emerald-400/40 to-green-800/40" },
];

const tabs = ["All", "Published", "Drafts", "Rendering"] as const;
type Tab = typeof tabs[number];

const statusBadge: Record<ProjectStatus, string> = {
  Published: "bg-primary/15 text-primary",
  Drafts: "bg-muted text-muted-foreground",
  Rendering: "bg-status-warning/15 text-status-warning",
};

export function RecentProjects() {
  const [active, setActive] = useState<Tab>("All");

  const filtered = projects.filter((p) => active === "All" || p.status === active);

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

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
        {filtered.map((p) => (
          <div
            key={p.id}
            className="group rounded-xl border border-border bg-card overflow-hidden hover:border-primary/40 transition-colors"
          >
            <div className={cn("relative aspect-video bg-gradient-to-br", p.thumb)}>
              <div className="absolute inset-0 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity bg-background/40">
                <div className="flex h-12 w-12 items-center justify-center rounded-full bg-primary text-primary-foreground">
                  <Play className="h-5 w-5 ml-0.5" fill="currentColor" />
                </div>
              </div>
              <div className="absolute bottom-2 right-2 flex items-center gap-1 rounded-md bg-background/70 backdrop-blur px-2 py-1 text-[10px] font-medium">
                <Clock className="h-3 w-3" />
                {p.duration}
              </div>
            </div>

            <div className="p-4">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <h3 className="text-sm font-medium truncate">{p.title}</h3>
                  <p className="text-xs text-muted-foreground mt-1">{p.updated}</p>
                </div>
                <button className="text-muted-foreground hover:text-foreground">
                  <MoreHorizontal className="h-4 w-4" />
                </button>
              </div>
              <div className="mt-3">
                <span className={cn("inline-flex items-center rounded-md px-2 py-0.5 text-[10px] font-medium", statusBadge[p.status])}>
                  {p.status}
                </span>
              </div>
            </div>
          </div>
        ))}

        {filtered.length === 0 && (
          <div className="col-span-full rounded-xl border border-dashed border-border p-12 text-center text-sm text-muted-foreground">
            No projects in {active}.
          </div>
        )}
      </div>
    </section>
  );
}
