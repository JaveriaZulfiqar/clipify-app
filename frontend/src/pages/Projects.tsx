import { useEffect, useState } from "react";
import { Plus, FolderOpen } from "lucide-react";
import { Link } from "react-router-dom";
import { DashboardLayout } from "@/components/DashboardLayout";
import { PageHeader } from "@/components/PageHeader";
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
      <div className="flex h-full flex-col">
        <PageHeader
          icon={FolderOpen}
          title="Projects"
          subtitle="Grouped by the channel or Page each video went to, then the ones not published yet"
          actions={
            <Link
              to="/new-project"
              className="flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground hover:bg-primary/90 transition-colors"
            >
              <Plus size={13} /> New Project
            </Link>
          }
        />

        <div className="flex-1 overflow-y-auto px-6 py-5 animate-in fade-in slide-in-from-bottom-1 duration-300">
          {error && (
            <div className="mb-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">{error}</div>
          )}

          <RecentProjects projects={projects} loading={loading} />
        </div>
      </div>
    </DashboardLayout>
  );
};

export default Projects;
