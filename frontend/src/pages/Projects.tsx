import { useEffect, useState } from "react";
import { Plus } from "lucide-react";
import { Link } from "react-router-dom";
import { DashboardLayout } from "@/components/DashboardLayout";
import { RecentProjects, type ProjectSummary } from "@/components/RecentProjects";
import { apiFetch } from "@/lib/apiClient";

const Projects = () => {
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    apiFetch<ProjectSummary[]>("/projects")
      .then(setProjects)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Could not load projects"))
      .finally(() => setLoading(false));
  }, []);

  return (
    <DashboardLayout>
      <div className="mx-auto max-w-7xl px-6 py-8">
        <div className="relative overflow-hidden mb-8 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-3xl font-bold bg-gradient-to-r from-primary to-emerald-300 bg-clip-text text-transparent">
              Projects
            </h1>
            <p className="text-sm text-muted-foreground mt-1">Every project you've created, with full version history.</p>
          </div>
          <Link
            to="/new-project"
            className="flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:bg-primary/90 transition-colors"
          >
            <Plus size={15} /> New Project
          </Link>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">{error}</div>
        )}

        <RecentProjects projects={projects} loading={loading} />
      </div>
    </DashboardLayout>
  );
};

export default Projects;
