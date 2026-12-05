import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ShieldCheck, Send, Loader2, CheckCircle2, AlertTriangle, FolderOpen, Youtube, Facebook, ExternalLink, Clock, X, Zap, CalendarClock, Lightbulb, Repeat2 } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { PageHeader } from "@/components/PageHeader";
import { PipelineStepper } from "@/components/PipelineStepper";
import { EmptyState } from "@/components/EmptyState";
import { apiFetch } from "@/lib/apiClient";
import { PublishedPopup, type PublishedPlace } from "@/components/PublishedPopup";
import { getCurrentProject } from "@/lib/projectStore";
import { ChosenThumbnail } from "@/components/ChosenThumbnail";
import { describePlaces } from "@/lib/reuse";

const cardClass = "rounded-xl border border-border bg-card p-5";
const labelClass = "text-sm font-medium text-foreground mb-2 block";
const inputClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary";

interface LinkedAccountLite {
  id: string;
  platform: string;
  display_name: string | null;
  needs_reauth?: boolean;
}

type JobStatus = "pending" | "uploading" | "published" | "failed" | "scheduled" | "canceled";

interface PublishJobRef {
  publish_job_id: string;
  account_id: string;
  platform: string;
  status: string;
}

interface PublishStatusResponse {
  publish_job_id: string;
  status: JobStatus;
  platform: string;
  external_url: string | null;
  error_message: string | null;
  title?: string | null;
  published_at?: string | null;
  scheduled_at: string | null;
}

const platformIcon: Record<string, typeof Youtube> = { youtube: Youtube, facebook: Facebook };

const TERMINAL: JobStatus[] = ["published", "failed", "canceled"];

// datetime-local wants "YYYY-MM-DDTHH:mm" in local time, 5 minutes out by default.
const defaultScheduleValue = () => {
  const d = new Date(Date.now() + 5 * 60 * 1000);
  d.setSeconds(0, 0);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
};

const Publish = () => {
  const project = getCurrentProject();
  const [accounts, setAccounts] = useState<LinkedAccountLite[]>([]);
  // Pre-flight: can the connected YouTube channel take a custom thumbnail yet? (false = needs phone verification)
  const [thumbReady, setThumbReady] = useState<boolean | null>(null);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [title, setTitle] = useState("");
  const [prediction, setPrediction] = useState<{ available: boolean; bucket?: string; percentile?: number | null; factor_vs_usual?: number; reasons?: { factor: string; effect: string }[]; reason?: string; evaluation?: { beats_baseline: boolean; videos: number; channels: number; spearman?: number | null; data?: string } | null } | null>(null);
  const [description, setDescription] = useState("");
  const [watermark, setWatermark] = useState(false);
  const [privacy, setPrivacy] = useState<"public" | "unlisted" | "private">("unlisted");
  type PolicyItem = { id: string; level: "ok" | "info" | "warn" | "block"; title: string; detail: string; fix: string; source: string };
  type PolicyReport = { status: "pass" | "warn" | "block"; platform: string; items: PolicyItem[]; disclaimer: string };
  // One report per platform being posted to: the same video can be fine for YouTube and too long for a Facebook Reel.
  type PolicyResult = { status: "pass" | "warn" | "block"; reports: PolicyReport[] };
  const [policy, setPolicy] = useState<PolicyResult | null>(null);
  const [policyLoading, setPolicyLoading] = useState(false);
  const [policyAck, setPolicyAck] = useState(false);

  const selectedPlatforms = () => {
    const chosen = [...new Set(accounts.filter((a) => selectedIds.includes(a.id)).map((a) => a.platform))];
    return chosen.length ? chosen.sort((a, b) => (a === "youtube" ? -1 : b === "youtube" ? 1 : 0)) : ["youtube"];
  };

  const runPolicyCheck = async (): Promise<PolicyResult | null> => {
    if (!project?.projectId) return null;
    setPolicyLoading(true);
    try {
      const report = await apiFetch<PolicyResult>("/publish/compliance-check", {
        method: "POST",
        body: JSON.stringify({ project_id: project.projectId, platforms: selectedPlatforms(), title, description }),
      });
      setPolicy(report);
      setPolicyAck(false);
      return report;
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not run the ready-to-publish check");
      return null;
    } finally {
      setPolicyLoading(false);
    }
  };
  const [scheduleMode, setScheduleMode] = useState<"now" | "schedule">("now");
  const [scheduledAt, setScheduledAt] = useState(defaultScheduleValue());
  const [submitting, setSubmitting] = useState(false);
  const [jobs, setJobs] = useState<PublishStatusResponse[]>([]);
  const [error, setError] = useState("");
  const [suggestion, setSuggestion] = useState<{
    platform: string; personalized: boolean; hour: number; day_of_week: number | null; label: string;
  } | null>(null);
  const pollRefs = useRef<Record<string, ReturnType<typeof setInterval>>>({});
  const navigate = useNavigate();
  // The jobs started by the last press of Publish, with the account each one goes to. When all of them are done, a pop-up in
  // each platform's colours says where the video went, then the app goes back Home.
  const [submitted, setSubmitted] = useState<Record<string, string | null>>({});
  const [popup, setPopup] = useState<{ places: PublishedPlace[]; failed: string[] } | null>(null);

  const startPolling = (jobId: string) => {
    if (pollRefs.current[jobId]) return;
    pollRefs.current[jobId] = setInterval(() => pollStatus(jobId), 4000);
  };

  useEffect(() => {
    const ids = Object.keys(submitted);
    if (ids.length === 0) return;
    const mine = jobs.filter((j) => ids.includes(j.publish_job_id));
    if (mine.length < ids.length || mine.some((j) => !TERMINAL.includes(j.status) && j.status !== "scheduled")) return;
    const done = mine.filter((j) => j.status === "published" || j.status === "scheduled");
    setSubmitted({});
    if (done.length === 0) return;                       // every one failed: the errors are shown on the page instead
    setPopup({
      places: done.map((j) => ({
        platform: j.platform, status: j.status as "published" | "scheduled", url: j.external_url,
        accountName: submitted[j.publish_job_id] ?? null, scheduledAt: j.scheduled_at,
      })),
      failed: mine.filter((j) => j.status === "failed").map((j) => j.platform),
    });
  }, [jobs, submitted]);

  const pollStatus = async (jobId: string) => {
    try {
      const s = await apiFetch<PublishStatusResponse>(`/publish/${jobId}/status`);
      setJobs((prev) => prev.map((j) => (j.publish_job_id === jobId ? s : j)));
      if (TERMINAL.includes(s.status)) {
        clearInterval(pollRefs.current[jobId]);
        delete pollRefs.current[jobId];
      }
    } catch (e: unknown) {
      console.error(e);
    }
  };

  // Custom thumbnails need a phone-verified channel; with several channels connected, check the YouTube one(s) being published to.
  // A rough, labelled estimate of how this title will do against the channel's usual video (backend/app/services/performance_model.py).
  useEffect(() => {
    if (title.trim().length < 3) { setPrediction(null); return; }
    const t = setTimeout(() => {
      apiFetch<NonNullable<typeof prediction>>("/analytics/predict", {
        method: "POST",
        body: JSON.stringify({ title, scheduled_at: scheduledAt ? new Date(scheduledAt).toISOString() : null }),
      }).then(setPrediction).catch(() => setPrediction(null));
    }, 600);
    return () => clearTimeout(t);
  }, [title, scheduledAt]);

  useEffect(() => {
    const yt = accounts.find((a) => a.platform === "youtube" && selectedIds.includes(a.id));
    if (!yt) { setThumbReady(null); return; }
    apiFetch<{ connected: boolean; can_set_thumbnails: boolean | null }>(`/accounts/youtube/thumbnail-status?account_id=${yt.id}`)
      .then((r) => setThumbReady(r.connected ? r.can_set_thumbnails : null))
      .catch(() => setThumbReady(null));
  }, [accounts, selectedIds]);

  useEffect(() => {
    apiFetch<(LinkedAccountLite & { needs_reauth?: boolean })[]>("/accounts")
      .then((accs) => {
        setAccounts(accs);
        // Default to every connected account selected — most projects are
        // meant to go out everywhere with the same video, so "publish to
        // all" should be the default, not something the user has to notice
        // and opt into by clicking each platform.
        if (accs.length > 0) setSelectedIds(accs.map((a) => a.id));
      })
      .catch(() => { /* silent — publish button below explains no accounts */ });

    // Restore this project's recent publish attempts on load — without this,
    // navigating away (e.g. to Export) and back always showed a blank form
    // with no sign a publish had even been tried, let alone scheduled ones
    // still waiting to fire.
    if (project?.projectId) {
      apiFetch<PublishStatusResponse[]>(`/publish/project/${project.projectId}`)
        .then((jobList) => {
          const recent = jobList.slice(0, 6);
          setJobs(recent);
          recent.forEach((j) => { if (!TERMINAL.includes(j.status)) startPolling(j.publish_job_id); });
        })
        .catch(() => { /* no prior publish history — fine, fresh form */ });
    }

    return () => { Object.values(pollRefs.current).forEach(clearInterval); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const toggleAccount = (id: string) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
    setPolicy(null);                                     // the check is per platform: a new choice needs a new check
  };

  // Only meaningful when every selected account is on the same platform —
  // with a mixed YouTube+Facebook selection there's no single "best time"
  // to suggest, so the chip just stays hidden rather than guessing which
  // platform to show.
  useEffect(() => {
    const platforms = new Set(accounts.filter((a) => selectedIds.includes(a.id)).map((a) => a.platform));
    if (platforms.size !== 1) { setSuggestion(null); return; }
    const platform = [...platforms][0];
    apiFetch<typeof suggestion>(`/analytics/suggested-time?platform=${platform}`)
      .then(setSuggestion)
      .catch(() => setSuggestion(null));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedIds, accounts]);

  const applySuggestion = () => {
    if (!suggestion) return;
    const now = new Date();
    const target = new Date(now);
    target.setHours(suggestion.hour, 0, 0, 0);
    if (suggestion.day_of_week !== null) {
      // Backend: 0=Monday..6=Sunday. JS Date#getDay(): 0=Sunday..6=Saturday.
      const jsTargetDay = (suggestion.day_of_week + 1) % 7;
      let diff = (jsTargetDay - now.getDay() + 7) % 7;
      if (diff === 0 && target <= now) diff = 7;
      target.setDate(now.getDate() + diff);
    } else if (target <= now) {
      target.setDate(now.getDate() + 1);
    }
    const pad = (n: number) => String(n).padStart(2, "0");
    setScheduledAt(`${target.getFullYear()}-${pad(target.getMonth() + 1)}-${pad(target.getDate())}T${pad(target.getHours())}:${pad(target.getMinutes())}`);
    setScheduleMode("schedule");
  };

  const handlePublish = async () => {
    if (!project?.projectId) { setError("Open a project with an assembled video first."); return; }
    if (selectedIds.length === 0) { setError("Select at least one platform to publish to."); return; }
    if (accounts.some((a) => selectedIds.includes(a.id) && a.needs_reauth)) {
      setError("Reconnect the account marked \"Reconnect needed\" first (Accounts page), or untick it.");
      return;
    }
    if (!title.trim()) { setError("Give the video a title."); return; }

    let scheduled_at: string | null = null;
    if (scheduleMode === "schedule") {
      if (!scheduledAt) { setError("Pick a date and time to schedule for."); return; }
      const dt = new Date(scheduledAt);
      if (Number.isNaN(dt.getTime()) || dt.getTime() <= Date.now()) {
        setError("Scheduled time must be in the future.");
        return;
      }
      scheduled_at = dt.toISOString();
    }

    // Policy gate: run the check, and if anything needs attention, stop until
    // the person has read it and confirmed.
    const report = policy ?? (await runPolicyCheck());
    if (report && report.status !== "pass" && !policyAck) {
      setError(report.status === "block"
        ? "The ready-to-publish check found serious issues — read them below, fix them or confirm, then publish again."
        : "The ready-to-publish check has warnings — read them below and tick the box to publish anyway.");
      return;
    }

    setError("");
    setSubmitting(true);
    try {
      const refs = await apiFetch<PublishJobRef[]>("/publish", {
        method: "POST",
        body: JSON.stringify({
          project_id: project.projectId, account_ids: selectedIds,
          title, description, watermark, privacy, scheduled_at,
        }),
      });
      const newJobs: PublishStatusResponse[] = refs.map((r) => ({
        publish_job_id: r.publish_job_id, status: r.status as JobStatus, platform: r.platform,
        external_url: null, error_message: null, scheduled_at,
      }));
      setJobs((prev) => [...newJobs, ...prev]);
      setSubmitted(Object.fromEntries(refs.map((r) => [r.publish_job_id, accounts.find((a) => a.id === r.account_id)?.display_name ?? null])));
      newJobs.forEach((j) => { if (!TERMINAL.includes(j.status) && j.status !== "scheduled") startPolling(j.publish_job_id); });
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not start publishing");
    } finally {
      setSubmitting(false);
    }
  };

  const [retryingThumb, setRetryingThumb] = useState<string | null>(null);
  const retryThumbnail = async (jobId: string) => {
    setRetryingThumb(jobId);
    try {
      await apiFetch(`/publish/${jobId}/retry-thumbnail`, { method: "POST" });
      setJobs((prev) => prev.map((j) => (j.publish_job_id === jobId ? { ...j, error_message: null } : j)));
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : "Could not attach the thumbnail";
      setJobs((prev) => prev.map((j) => (j.publish_job_id === jobId ? { ...j, error_message: msg } : j)));
    } finally {
      setRetryingThumb(null);
    }
  };

  const cancelJob = async (jobId: string) => {
    try {
      await apiFetch(`/publish/${jobId}`, { method: "DELETE" });
      setJobs((prev) => prev.map((j) => (j.publish_job_id === jobId ? { ...j, status: "canceled" } : j)));
      if (pollRefs.current[jobId]) { clearInterval(pollRefs.current[jobId]); delete pollRefs.current[jobId]; }
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not cancel this scheduled publish");
    }
  };

  return (
    <DashboardLayout>
      {popup && <PublishedPopup places={popup.places} failed={popup.failed} onStay={() => setPopup(null)} onHome={() => navigate("/")} />}
      <div className="flex h-full flex-col">
        <PageHeader
          icon={Send}
          title="Publish"
          subtitle="Send the assembled video to one or more connected accounts, now or on a schedule"
          stepper={<PipelineStepper current="publish" />}
          actions={
            <button
              onClick={handlePublish}
              disabled={submitting}
              className="relative overflow-hidden flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground shadow-md shadow-primary/30 hover:brightness-110 active:scale-95 transition-all disabled:opacity-50"
            >
              {submitting
                ? <><Loader2 size={13} className="animate-spin" /> Starting…</>
                : scheduleMode === "schedule"
                ? <><CalendarClock size={13} /> Schedule</>
                : <><Send size={13} /> Publish now</>}
            </button>
          }
        />

        <div className="flex-1 overflow-y-auto px-6 py-5 animate-in fade-in slide-in-from-bottom-1 duration-300">
          {project?.reuseOf && (
            <div className="mb-4 flex items-start gap-3 rounded-lg border border-accent-2/30 bg-accent-2/10 p-3.5 text-sm text-foreground">
              <Repeat2 size={16} className="mt-0.5 shrink-0 text-accent-2" />
              <span>
                You are reusing <b>{project.reuseOf.title}</b>
                {project.reuseOf.published.length > 0 ? <>, already published to {describePlaces(project.reuseOf.published)}</> : <> (not published yet)</>}.
                {" "}Pick the same account to post it again, or a different channel or Page to reuse it there.
              </span>
            </div>
          )}
          {project?.projectId && <ChosenThumbnail projectId={project.projectId} />}
          {thumbReady === false && (
            <div className="mb-4 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3.5 text-sm text-amber-500">
              Your YouTube channel can't take custom thumbnails yet — YouTube requires phone verification for that.{" "}
              <a href="https://www.youtube.com/verify" target="_blank" rel="noreferrer" className="underline">Verify the channel</a> (it can take up to a day to switch on).
              Your video will still publish; afterwards press "Retry thumbnail" and it will be attached.
            </div>
          )}
          {(!project?.projectId || accounts.length === 0) && (
            <div className="flex flex-col gap-2 mb-4">
              {!project?.projectId && (
                <div className="rounded-lg border border-primary/30 bg-primary/5 p-3.5 text-sm text-foreground flex items-center gap-3">
                  <FolderOpen size={16} className="text-primary shrink-0" />
                  <span>No project selected. <Link to="/projects" className="text-primary hover:underline ml-1">Open one</Link> with an assembled video first.</span>
                </div>
              )}
              {accounts.length === 0 && (
                <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3.5 text-sm text-amber-200/90">
                  No accounts connected yet. <Link to="/accounts" className="text-primary hover:underline">Connect YouTube or Facebook</Link> first.
                </div>
              )}
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className={`${cardClass} border-t-2 border-t-primary/50`}>
              <div className="flex flex-col gap-4">
                <div>
                  <label className={labelClass}>Publish to (select one or more)</label>
                  <div className="flex gap-2 flex-wrap">
                    {accounts.map((acc) => {
                      const Icon = platformIcon[acc.platform] ?? Send;
                      const selected = selectedIds.includes(acc.id);
                      return (
                        <button
                          key={acc.id}
                          onClick={() => toggleAccount(acc.id)}
                          className={`flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-semibold transition-colors
                            ${selected ? "opt opt-on" : "opt"}`}
                        >
                          <Icon size={14} /> {acc.display_name ?? acc.platform}
                          {acc.needs_reauth && <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] text-amber-300">Reconnect needed</span>}
                          {selected && <CheckCircle2 size={13} />}
                        </button>
                      );
                    })}
                  </div>
                  {accounts.some((a) => a.needs_reauth) && (
                    <div className="mt-2 flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/5 p-3 text-xs text-amber-200/90">
                      <AlertTriangle size={14} className="mt-0.5 shrink-0" />
                      <span>
                        YouTube no longer accepts the saved permission for {accounts.filter((a) => a.needs_reauth).map((a) => a.display_name ?? a.platform).join(", ")}.
                        {" "}<Link to="/accounts" className="text-primary underline">Reconnect it on the Accounts page</Link>, then come back and publish.
                      </span>
                    </div>
                  )}
                </div>

                <div>
                  <label className={labelClass}>When</label>
                  <div className="flex gap-2">
                    <button
                      onClick={() => setScheduleMode("now")}
                      className={`flex-1 flex items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors
                        ${scheduleMode === "now" ? "opt opt-on" : "opt"}`}
                    >
                      <Zap size={14} /> Post now
                    </button>
                    <button
                      onClick={() => setScheduleMode("schedule")}
                      className={`flex-1 flex items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors
                        ${scheduleMode === "schedule" ? "opt opt-on" : "opt"}`}
                    >
                      <CalendarClock size={14} /> Schedule for later
                    </button>
                  </div>
                  {scheduleMode === "schedule" && (
                    <input
                      type="datetime-local"
                      className={`${inputClass} mt-2`}
                      value={scheduledAt}
                      min={defaultScheduleValue()}
                      onChange={(e) => setScheduledAt(e.target.value)}
                    />
                  )}
                  {suggestion && (
                    <button
                      onClick={applySuggestion}
                      className="mt-2 flex w-full items-start gap-2 rounded-lg border border-primary/30 bg-primary/5 px-3 py-2 text-left text-xs text-foreground hover:bg-primary/10 transition-colors"
                    >
                      <Lightbulb size={13} className="text-primary shrink-0 mt-0.5" />
                      <span>
                        {suggestion.personalized ? "Best time to post: " : "Suggested time: "}
                        <strong>{suggestion.label}</strong>
                        {!suggestion.personalized && <span className="text-muted-foreground"> — personalizes once you have a few published videos</span>}
                      </span>
                    </button>
                  )}
                </div>

                <div>
                  <label className={labelClass}>Title</label>
                  <input className={inputClass} value={title} onChange={(e) => { setTitle(e.target.value); setPolicy(null); }} placeholder="Video title" maxLength={100} />
                  {prediction && (
                    <p className="mt-1.5 text-xs text-muted-foreground" data-testid="prediction">
                      {prediction.available ? (
                        <>
                          <span className="font-medium text-foreground">
                            {prediction.percentile != null ? `Title strength: ${prediction.percentile}th percentile` : "Title strength estimate"}
                          </span>
                          {prediction.percentile != null && <> (higher than {prediction.percentile}% of the titles the model was tested on)</>}
                          {prediction.reasons && prediction.reasons.length > 0 && <> — {prediction.reasons.map((r) => `${r.factor} (${r.effect === "up" ? "helps" : "hurts"})`).join(", ")}</>}
                          . A modest signal, not a promise
                          {prediction.evaluation?.spearman != null && <> (on {prediction.evaluation.channels?.toLocaleString()} channels it had never seen it ranked videos with correlation {prediction.evaluation.spearman.toFixed(2)}; 0 would be chance)</>}
                          {!prediction.evaluation?.beats_baseline && <>; in testing it did not clearly beat a plain guess</>}
                          . Trained on YouNiverse data (CC BY 4.0).
                        </>
                      ) : "Performance estimate: not available until a model has been trained on past videos."}
                    </p>
                  )}
                </div>

                <div>
                  <label className={labelClass}>Description</label>
                  <textarea className={`${inputClass} min-h-20 resize-y`} value={description} onChange={(e) => { setDescription(e.target.value); setPolicy(null); }} placeholder="Optional description / caption" />
                </div>

                <div>
                  <label className={labelClass}>Who can watch it on YouTube</label>
                  <div className="flex gap-2" role="radiogroup" aria-label="YouTube visibility">
                    {([["unlisted", "Unlisted"], ["public", "Public"], ["private", "Private"]] as const).map(([value, label]) => (
                      <button
                        key={value}
                        type="button"
                        role="radio"
                        aria-checked={privacy === value}
                        onClick={() => setPrivacy(value)}
                        className={`flex-1 rounded-lg px-3 py-2 text-sm font-semibold transition-colors ${privacy === value ? "opt opt-on" : "opt"}`}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                  <p className="mt-1.5 text-xs text-muted-foreground">
                    {privacy === "unlisted" && "Anyone with the link can watch. It does not appear in search or on your channel page."}
                    {privacy === "public" && "Everyone can find it. YouTube may still keep videos from apps it has not reviewed as private; if so, change it in YouTube Studio."}
                    {privacy === "private" && "Only you can watch it."}
                  </p>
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

              <div className="mt-4 rounded-lg border border-border p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <ShieldCheck size={15} className="text-primary" />
                  <span className="text-sm font-semibold text-foreground">Ready to publish?</span>
                  <button
                    onClick={runPolicyCheck}
                    disabled={policyLoading || !project?.projectId}
                    className="ml-auto flex items-center gap-1.5 rounded-lg bg-secondary px-3 py-1.5 text-xs font-semibold text-foreground hover:bg-secondary/80 disabled:opacity-50"
                  >
                    {policyLoading ? <><Loader2 size={12} className="animate-spin" /> Checking…</> : policy ? "Check again" : "Run check"}
                  </button>
                </div>
                {!policy && !policyLoading && (
                  <p className="mt-2 text-xs text-muted-foreground">
                    Checks, separately for {selectedPlatforms().map((p) => (p === "facebook" ? "Facebook" : "YouTube")).join(" and ")}, that the video and thumbnail are ready and that the title, description and script follow that platform's rules. It also runs automatically when you press Publish.
                  </p>
                )}
                {policy && (
                  <div className="mt-3 flex flex-col gap-3">
                    {policy.reports.map((report) => {
                      const fb = report.platform === "facebook";
                      const PIcon = fb ? Facebook : Youtube;
                      return (
                        <div key={report.platform} className="overflow-hidden rounded-lg border border-border">
                          <div className="flex items-center gap-2 px-3 py-2 text-white" style={{ background: fb ? "#1877F2" : "#FF0000" }}>
                            <PIcon size={14} />
                            <span className="text-xs font-bold">{fb ? "Facebook Reels" : "YouTube Shorts"}</span>
                            <span className="ml-auto rounded-full bg-white/20 px-2 py-0.5 text-[11px] font-semibold">
                              {report.status === "pass" ? "No problems found" : report.status === "warn" ? "Some things need a look" : "Serious issues found"}
                            </span>
                          </div>
                          <div className="flex flex-col gap-2 p-2.5">
                            {report.items.map((i) => (
                              <div key={i.id + i.title} className={`rounded-md border px-2.5 py-2 text-xs ${
                                i.level === "block" ? "border-red-500/40 bg-red-500/5" : i.level === "warn" ? "border-amber-500/40 bg-amber-500/5" : "border-border bg-secondary/30"}`}>
                                <p className="font-medium text-foreground">{i.title}</p>
                                <p className="mt-0.5 text-muted-foreground">{i.detail}</p>
                                {i.fix && <p className="mt-0.5 text-foreground/80">Fix: {i.fix}</p>}
                                {i.source && <a href={i.source} target="_blank" rel="noreferrer" className="mt-0.5 inline-block text-primary hover:underline">Read the rule</a>}
                              </div>
                            ))}
                            <p className="text-[11px] text-muted-foreground">{report.disclaimer}</p>
                          </div>
                        </div>
                      );
                    })}
                    {policy.status !== "pass" && (
                      <label className="flex cursor-pointer items-start gap-2 text-xs text-muted-foreground">
                        <input type="checkbox" checked={policyAck} onChange={(e) => setPolicyAck(e.target.checked)} className="mt-0.5" />
                        <span>I've read these and want to publish anyway.</span>
                      </label>
                    )}
                  </div>
                )}
              </div>

              {error && (
                <div className="mt-4 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-400">{error}</div>
              )}
            </div>

            <div className={`${cardClass} border-t-2 border-t-primary/50`}>
              {jobs.length === 0 ? (
                <EmptyState icon={Send} title="Nothing published yet" description="Fill in the details and hit Publish — status will show up here." />
              ) : (
                <div className="flex flex-col gap-3 max-h-[26rem] overflow-y-auto pr-1">
                  {jobs.map((job) => {
                    const Icon = platformIcon[job.platform] ?? Send;
                    return (
                      <div key={job.publish_job_id} className="rounded-lg border border-border bg-background/50 p-3">
                        <div className="flex items-center gap-2.5">
                          <Icon size={15} className="text-muted-foreground shrink-0" />
                          {job.status === "published" ? (
                            <CheckCircle2 size={16} className="text-primary shrink-0" />
                          ) : job.status === "failed" ? (
                            <AlertTriangle size={16} className="text-red-400 shrink-0" />
                          ) : job.status === "canceled" ? (
                            <X size={16} className="text-muted-foreground shrink-0" />
                          ) : job.status === "scheduled" ? (
                            <Clock size={16} className="text-amber-400 shrink-0" />
                          ) : (
                            <Loader2 size={16} className="text-primary animate-spin shrink-0" />
                          )}
                          <div className="flex-1 min-w-0">
                            <p className="text-sm font-medium capitalize">
                              {job.platform} ·{" "}
                              {job.status === "published" ? "Published"
                                : job.status === "failed" ? "Failed"
                                : job.status === "canceled" ? "Canceled"
                                : job.status === "scheduled" ? "Scheduled"
                                : job.status === "uploading" ? "Uploading…"
                                : "Queued…"}
                            </p>
                            {job.status === "scheduled" && job.scheduled_at && (
                              <p className="text-xs text-muted-foreground">
                                {new Date(job.scheduled_at).toLocaleString()}
                              </p>
                            )}
                            {job.error_message && (
                              <div>
                                <p className="text-xs text-red-400 mt-0.5">{job.error_message}</p>
                                {job.error_message.includes("thumbnail could not be attached") && (
                                  <button
                                    onClick={() => retryThumbnail(job.publish_job_id)}
                                    disabled={retryingThumb === job.publish_job_id}
                                    className="mt-1 mr-3 inline-flex items-center gap-1 rounded-md bg-primary px-2.5 py-1 text-[11px] font-semibold text-primary-foreground hover:brightness-110 disabled:opacity-50"
                                  >
                                    {retryingThumb === job.publish_job_id ? <Loader2 size={11} className="animate-spin" /> : null} Retry thumbnail
                                  </button>
                                )}
                                {job.error_message.toLowerCase().includes("reconnect") && (
                                  <Link to="/accounts" className="text-xs text-primary hover:underline">Reconnect this account →</Link>
                                )}
                              </div>
                            )}
                          </div>
                          {job.status === "scheduled" && (
                            <button
                              onClick={() => cancelJob(job.publish_job_id)}
                              className="text-[10px] text-muted-foreground hover:text-red-400 transition-colors flex items-center gap-0.5 shrink-0"
                            >
                              <X size={10} /> Cancel
                            </button>
                          )}
                        </div>
                        {job.status === "published" && job.external_url && (
                          <div className="mt-2 pl-[3.375rem]">
                            <a href={job.external_url} target="_blank" rel="noreferrer" className="flex items-center gap-1.5 text-xs text-primary hover:underline w-fit">
                              <ExternalLink size={12} /> View live
                            </a>
                            {job.platform === "youtube" && (
                              <p className="text-[11px] text-muted-foreground mt-1 max-w-xs">
                                YouTube typically takes a few minutes to finish processing a fresh upload —
                                if it says "processing" when you open it, that's normal.
                              </p>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
};

export default Publish;
