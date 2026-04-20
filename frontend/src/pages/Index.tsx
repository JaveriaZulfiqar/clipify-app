import { Link } from "react-router-dom";
import { Plus } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { LinkedAccounts } from "@/components/LinkedAccounts";
import { RecentProjects } from "@/components/RecentProjects";

const Index = () => {
  return (
    <DashboardLayout>
      <div className="mx-auto max-w-7xl px-6 py-8 space-y-10">
        {/* Header */}
        <header className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
            <p className="text-sm text-muted-foreground mt-1">
              Welcome back — here's what's happening with your clips.
            </p>
          </div>
          <Link
            to="/new-project"
            className="inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2.5 text-sm font-medium text-primary-foreground hover:bg-primary/90 transition-colors"
          >
            <Plus className="h-4 w-4" />
            New Project
          </Link>
        </header>

        <LinkedAccounts />
        <RecentProjects />
      </div>
    </DashboardLayout>
  );
};

export default Index;
