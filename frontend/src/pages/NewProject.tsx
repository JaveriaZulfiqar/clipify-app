import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useNavigate, Link } from "react-router-dom";
import { FolderPlus, Monitor, ArrowRight, Loader2, LayoutTemplate } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { apiFetch } from "@/lib/apiClient";
import { startNewProject } from "@/lib/projectStore";

const projectSchema = z.object({
  title: z.string().trim().min(1, "Project name is required").max(120, "Keep it under 120 characters"),
  platform: z.enum(["youtube", "facebook"]),
});

type ProjectForm = z.infer<typeof projectSchema>;

type ProjectResponse = {
  id: string;
  title: string;
  platform: string;
  job_id: string | null;
};

const labelClass = "text-sm font-medium text-foreground mb-2 block";
const inputClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary";
const cardClass = "rounded-xl border border-border bg-card p-6";

const NewProject = () => {
  const navigate = useNavigate();
  const [serverError, setServerError] = useState("");
  const {
    register,
    handleSubmit,
    watch,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<ProjectForm>({
    resolver: zodResolver(projectSchema),
    defaultValues: { title: "", platform: "youtube" },
  });

  const platform = watch("platform");

  const onSubmit = async (data: ProjectForm) => {
    setServerError("");
    try {
      const project = await apiFetch<ProjectResponse>("/projects", {
        method: "POST",
        body: JSON.stringify(data),
      });
      startNewProject({
        projectId: project.id,
        topic: "",
        platform: project.platform === "youtube" ? "YouTube Shorts" : "Facebook Reels",
      });
      navigate("/input");
    } catch (e: unknown) {
      setServerError(e instanceof Error ? e.message : "Could not create project");
    }
  };

  return (
    <DashboardLayout>
      <div className="mx-auto max-w-2xl px-6 py-8">
        <div className="relative overflow-hidden mb-8">
          <div className="absolute -top-4 -left-4 w-24 h-24 bg-primary/20 rounded-full blur-2xl" />
          <h1 className="relative text-3xl font-bold bg-gradient-to-r from-primary to-emerald-300 bg-clip-text text-transparent">
            New Project
          </h1>
          <p className="text-sm text-muted-foreground mt-1">Name your project and pick a target platform to get started.</p>
          <Link to="/templates" className="relative text-xs text-primary hover:underline flex items-center gap-1 mt-2">
            <LayoutTemplate size={12} /> Or start from a template →
          </Link>
        </div>

        <form onSubmit={handleSubmit(onSubmit)} className={`${cardClass} border-t-2 border-t-primary/50`}>
          <div className="flex items-center gap-3 mb-5">
            <div className="rounded-lg bg-primary/10 p-2 text-primary"><FolderPlus size={16} /></div>
            <h2 className="text-base font-semibold text-foreground">Project Details</h2>
          </div>

          <div className="flex flex-col gap-5">
            <div>
              <label className={labelClass}>Project Name</label>
              <input
                type="text"
                className={inputClass}
                placeholder="e.g. Top 5 AI tools for students"
                {...register("title")}
              />
              {errors.title && <p className="text-xs text-red-400 mt-1">{errors.title.message}</p>}
            </div>

            <div>
              <Monitor size={16} className="text-primary mb-2" />
              <label className={labelClass}>Target Platform</label>
              <div className="flex gap-2">
                {(["youtube", "facebook"] as const).map((p) => (
                  <button
                    key={p}
                    type="button"
                    onClick={() => setValue("platform", p)}
                    className={`flex-1 flex items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors
                      ${platform === p ? "bg-primary text-primary-foreground" : "bg-secondary text-foreground hover:bg-secondary/80"}`}
                  >
                    {p === "youtube" ? "YouTube Shorts" : "Facebook Reels"}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {serverError && (
            <div className="mt-4 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-400">
              {serverError}
            </div>
          )}

          <button
            type="submit"
            disabled={isSubmitting}
            className="mt-6 w-full flex items-center justify-center gap-3 rounded-lg bg-gradient-to-r from-primary to-emerald-400 px-4 py-3 text-sm font-semibold text-primary-foreground hover:opacity-90 transition-opacity shadow-lg shadow-primary/25 disabled:opacity-50"
          >
            {isSubmitting
              ? <><Loader2 size={16} className="animate-spin" /> Creating…</>
              : <><span>Create Project &amp; Continue</span><ArrowRight size={16} /></>}
          </button>
        </form>
      </div>
    </DashboardLayout>
  );
};

export default NewProject;
