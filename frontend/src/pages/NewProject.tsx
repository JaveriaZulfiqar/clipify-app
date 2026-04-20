import { DashboardLayout } from "@/components/DashboardLayout";

const NewProject = () => {
  return (
    <DashboardLayout>
      <div className="mx-auto max-w-7xl px-6 py-8">
        <h1 className="text-2xl font-semibold tracking-tight">New Project</h1>
        <p className="text-sm text-muted-foreground mt-1">Start something fresh.</p>

        <div className="mt-8 rounded-xl border border-dashed border-border bg-card/50 p-16 text-center text-sm text-muted-foreground">
          New project workspace coming soon.
        </div>
      </div>
    </DashboardLayout>
  );
};

export default NewProject;
