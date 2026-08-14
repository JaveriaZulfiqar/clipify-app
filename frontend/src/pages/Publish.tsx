import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Send, Loader2, CheckCircle2, AlertTriangle, FolderOpen, Youtube, Facebook, ExternalLink } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { apiFetch } from "@/lib/apiClient";
import { getCurrentProject } from "@/lib/projectStore";

const cardClass = "rounded-xl border border-border bg-card p-6";
const labelClass = "text-sm font-medium text-foreground mb-2 block";
const inputClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary";

interface LinkedAccountLite {
  id: string;
  platform: string;
  display_name: string | null;
}

interface PublishStatusResponse {
  publish_job_id: string;
  status: "pending" | "uploading" | "published" | "failed";
  platform: string;
  external_url: string | null;
  error_message: string | null;
}

const platformIcon: Record<string, typeof Youtube> = { youtube: Youtube, facebook: Facebook };

const Publish = () => {
  const project = getCurrentProject();
  const [accounts, setAccounts] = useState<LinkedAccountLite[]>([]);
  const [accountId, setAccountId] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [watermark, setWatermark] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [status, setStatus] = useState<PublishStatusResponse | null>(null);
  const [error, setError] = useState("");
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    apiFetch<LinkedAccountLite[]>("/accounts")
      .then((accs) => {
        setAccounts(accs);
        if (accs.length > 0) setAccountId(accs[0].id);
      })
      .catch(() => { /* silent — publish button below explains no accounts */ });

    // Restore this project's most recent publish attempt on load — without
    // this, navigating away (e.g. to Export) and back always showed a blank
    // form with no sign a publish had even been tried, let alone that it
    // failed and why. A still-in-progress attempt resumes polling too.
    if (project?.projectId) {
      apiFetch<PublishStatusResponse[]>(`/publish/project/${project.projectId}`)
        .then((jobs) => {
          const latest = jobs[0];
          if (!latest) return;
          setStatus(latest);
          if (latest.status === "pending" || latest.status === "uploading") {
            pollRef.current = setInterval(() => pollStatus(latest.publish_job_id), 4000);
          }
        })
        .catch(() => { /* no prior publish history — fine, fresh form */ });
    }

    return () => { if (pollRef.current) clearInterval(pollRef.current); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const pollStatus = async (jobId: string) => {
    try {
      const s = await apiFetch<PublishStatusResponse>(`/publish/${jobId}/status`);
      setStatus(s);
      if (s.status === "published" || s.status === "failed") {
        if (pollRef.current) clearInterval(pollRef.current);
      }
    } catch (e: unknown) {
      console.error(e);
    }
  };

  const handlePublish = async () => {
    if (!project?.projectId) { setError("Open a project with an assembled video first."); return; }
    if (!accountId) { setError("Connect a YouTube or Facebook account first."); return; }
    if (!title.trim()) { setError("Give the video a title."); return; }
    setError("");
    setSubmitting(true);
    try {
      const res = await apiFetch<{ publish_job_id: string; status: string }>("/publish", {
        method: "POST",
        body: JSON.stringify({
          project_id: project.projectId, account_id: accountId,
          title, description, watermark,
        }),
      });
      setStatus({ publish_job_id: res.publish_job_id, status: "pending", platform: "", external_url: null, error_message: null });
      pollRef.current = setInterval(() => pollStatus(res.publish_job_id), 4000);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not start publishing");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <DashboardLayout>
      <div className="mx-auto max-w-3xl px-6 py-8">
        <div className="relative overflow-hidden mb-8">
          <div className="absolute -top-4 -left-4 w-24 h-24 bg-primary/20 rounded-full blur-2xl" />
          <h1 className="relative text-3xl font-bold bg-gradient-to-r from-primary to-emerald-300 bg-clip-text text-transparent">
            Publish
          </h1>
          <p className="text-sm text-muted-foreground mt-1">Send the assembled video straight to a connected YouTube or Facebook account.</p>
        </div>

        {!project?.projectId && (
          <div className="mb-6 rounded-lg border border-primary/30 bg-primary/5 p-4 text-sm text-foreground flex items-center gap-3">
            <FolderOpen size={16} className="text-primary shrink-0" />
            No project selected. <Link to="/projects" className="text-primary hover:underline ml-1">Open one</Link> with an assembled video first.
          </div>
        )}

        {accounts.length === 0 && (
          <div className="mb-6 rounded-lg border border-amber-500/30 bg-amber-500/5 p-4 text-sm text-amber-200/90">
            No accounts connected yet. <Link to="/accounts" className="text-primary hover:underline">Connect YouTube or Facebook</Link> first.
          </div>
        )}

        <div className={`${cardClass} border-t-2 border-t-primary/50`}>
          <div className="flex flex-col gap-5">
            <div>
              <label className={labelClass}>Publish to</label>
              <div className="flex gap-2 flex-wrap">
                {accounts.map((acc) => {
                  const Icon = platformIcon[acc.platform] ?? Send;
                  return (
                    <button
                      key={acc.id}
                      onClick={() => setAccountId(acc.id)}
                      className={`flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors
                        ${accountId === acc.id ? "bg-primary text-primary-foreground" : "bg-secondary text-foreground hover:bg-secondary/80"}`}
                    >
                      <Icon size={14} /> {acc.display_name ?? acc.platform}
                    </button>
                  );
                })}
              </div>
            </div>

            <div>
              <label className={labelClass}>Title</label>
              <input className={inputClass} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Video title" maxLength={100} />
            </div>

            <div>
              <label className={labelClass}>Description</label>
              <textarea className={`${inputClass} min-h-24 resize-y`} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Optional description / caption" />
            </div>

            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-foreground">Add Clipify watermark</span>
              <button
                onClick={() => setWatermark(!watermark)}
                className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors cursor-pointer ${watermark ? "bg-primary" : "bg-secondary"}`}
              >
                <span className={`inline-block h-4 w-4 rounded-full bg-white transform transition-transform ${watermark ? "translate-x-6" : "translate-x-1"}`} />
              </button>
            </div>
          </div>

          <button
            onClick={handlePublish}
            disabled={submitting || status?.status === "pending" || status?.status === "uploading"}
            className="mt-6 relative w-full overflow-hidden flex items-center justify-center gap-2 rounded-lg bg-primary px-4 py-3 text-sm font-semibold text-primary-foreground shadow-md shadow-primary/30 hover:brightness-110 active:scale-[0.99] transition-all disabled:opacity-50 before:absolute before:inset-0 before:bg-gradient-to-b before:from-white/15 before:to-transparent before:pointer-events-none"
          >
            {submitting || status?.status === "pending" || status?.status === "uploading"
              ? <><Loader2 size={14} className="animate-spin" /> {status?.status === "uploading" ? "Uploading…" : "Starting…"}</>
              : <><Send size={14} /> Publish</>}
          </button>
        </div>

        {error && (
          <div className="mt-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">{error}</div>
        )}

        {status && (
          <div className={`${cardClass} mt-6`}>
            <div className="flex items-center gap-3">
              {status.status === "published" ? (
                <CheckCircle2 size={16} className="text-primary" />
              ) : status.status === "failed" ? (
                <AlertTriangle size={16} className="text-red-400" />
              ) : (
                <Loader2 size={16} className="text-primary animate-spin" />
              )}
              <div>
                <p className="text-sm font-medium">
                  {status.status === "published" ? "Published!"
                    : status.status === "failed" ? "Publish failed"
                    : status.status === "uploading" ? "Uploading to platform…"
                    : "Queued…"}
                </p>
                {status.error_message && <p className="text-xs text-red-400 mt-1">{status.error_message}</p>}
              </div>
            </div>
            {status.external_url && (
              <a href={status.external_url} target="_blank" rel="noreferrer" className="mt-4 flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all w-fit">
                <ExternalLink size={13} /> View live
              </a>
            )}
          </div>
        )}
      </div>
    </DashboardLayout>
  );
};

export default Publish;
