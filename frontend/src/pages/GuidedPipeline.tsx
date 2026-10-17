import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Workflow, Loader2, Check, ArrowLeft, Square, RefreshCw, ArrowRight } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { PageHeader } from "@/components/PageHeader";
import { apiFetch } from "@/lib/apiClient";
import { ensureProjectId, getCurrentProject, startNewProject, updateCurrentProject } from "@/lib/projectStore";

// Module 8: one guided run (script → voice → video) paused for review after every stage. Backed by the LangGraph pipeline (/graph/*): its state is
// checkpointed in the database, so a run can be left and resumed, sent back to the same stage with notes, or to an earlier stage, without restarting.

const STAGES = ["script", "voice", "assembly"] as const;
type Stage = (typeof STAGES)[number];
const LABEL: Record<Stage, string> = { script: "Script", voice: "Voice", assembly: "Video" };

type Run = {
  thread_id: string; status: "awaiting_review" | "complete" | "stopped"; stage: Stage; checkpointer?: string;
  output?: Record<string, unknown>; history: { stage: string; action: string; feedback: string }[];
};

const card = "rounded-xl border border-border bg-card p-5";
const input = "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary";
const btn = "flex items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold transition-all active:scale-95 disabled:opacity-50";

const GuidedPipeline = () => {
  const [topic, setTopic] = useState(getCurrentProject()?.topic ?? "");
  const [style, setStyle] = useState("educational");
  const [tone, setTone] = useState("casual");
  const [duration, setDuration] = useState("30");
  const [run, setRun] = useState<Run | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");
  const [edited, setEdited] = useState("");
  const [hook, setHook] = useState(0);
  const [voiceTone, setVoiceTone] = useState("casual");
  const [gender, setGender] = useState("female");
  const [music, setMusic] = useState(false);
  const [captionStyle, setCaptionStyle] = useState("bold");
  const [renderStatus, setRenderStatus] = useState("");

  const out = (run?.output ?? {}) as Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
  useEffect(() => { if (run?.stage === "script" && typeof out.script === "string") setEdited(out.script); }, [run?.stage, out.script]);

  // While the video renders, follow its status so "Approve" only unlocks when it is done.
  useEffect(() => {
    if (run?.stage !== "assembly" || run.status !== "awaiting_review" || !out.job_id) return;
    let stop = false;
    const tick = async () => {
      try {
        const s = await apiFetch<{ status: string }>(`/video/${out.job_id}/status`);
        if (!stop) setRenderStatus(s.status);
        if (!stop && s.status !== "complete" && s.status !== "failed") setTimeout(tick, 5000);
      } catch { if (!stop) setTimeout(tick, 8000); }
    };
    tick();
    return () => { stop = true; };
  }, [run?.stage, run?.status, out.job_id]);

  const call = async (label: string, path: string, body: object) => {
    setBusy(label); setError("");
    try { setRun(await apiFetch<Run>(path, { method: "POST", body: JSON.stringify(body) })); setFeedback(""); setRenderStatus(""); }
    catch (e: unknown) { setError(e instanceof Error ? e.message : "Something went wrong"); }
    finally { setBusy(""); }
  };

  const start = async () => {
    if (!topic.trim()) { setError("Enter a topic first"); return; }
    setBusy("start"); setError("");
    try {
      startNewProject();
      const projectId = await ensureProjectId(topic);
      updateCurrentProject({ topic, style, tone, duration });
      setRun(await apiFetch<Run>("/graph/start", { method: "POST", body: JSON.stringify({ project_id: projectId, topic, style, tone, duration }) }));
    } catch (e: unknown) { setError(e instanceof Error ? e.message : "Could not start"); }
    finally { setBusy(""); }
  };

  const settingsFor = (): Record<string, unknown> => {
    if (run?.stage === "script") return { hook_index: hook };
    if (run?.stage === "voice") return { tone: voiceTone, gender, bg_music: music };
    return { caption_style: captionStyle };
  };
  const resume = (action: string, extra: object = {}) => call(action, "/graph/resume", { thread_id: run!.thread_id, action, ...extra });
  const idx = run ? STAGES.indexOf(run.stage) : -1;

  return (
    <DashboardLayout>
      <div className="flex h-full flex-col">
        <PageHeader icon={Workflow} title="Guided pipeline" subtitle="Script, voice and video one stage at a time: approve, send back with notes, or go back and change an earlier stage" />
        <div className="flex-1 overflow-y-auto px-6 py-5 flex flex-col gap-4 max-w-4xl">
          {error && <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-400">{error}</div>}

          {!run && (
            <div className={`${card} flex flex-col gap-3`}>
              <textarea className={input} rows={3} placeholder="What is the video about?" value={topic} onChange={(e) => setTopic(e.target.value)} />
              <div className="grid grid-cols-3 gap-3">
                <select className={input} value={style} onChange={(e) => setStyle(e.target.value)}>
                  {["educational", "storytelling", "listicle", "news", "cash-cow", "motivational"].map((s) => <option key={s}>{s}</option>)}
                </select>
                <select className={input} value={tone} onChange={(e) => setTone(e.target.value)}>{["casual", "formal", "energetic"].map((s) => <option key={s}>{s}</option>)}</select>
                <select className={input} value={duration} onChange={(e) => setDuration(e.target.value)}>{["15", "30", "60"].map((s) => <option key={s} value={s}>{s} seconds</option>)}</select>
              </div>
              <button onClick={start} disabled={!!busy} className={`${btn} bg-primary text-primary-foreground`}>
                {busy ? <><Loader2 size={13} className="animate-spin" /> Writing the script…</> : <>Start <ArrowRight size={13} /></>}
              </button>
            </div>
          )}

          {run && (
            <>
              <div className="flex items-center gap-2 text-xs">
                {STAGES.map((s, i) => (
                  <div key={s} className="flex items-center gap-2">
                    <span className={`rounded-full px-3 py-1 border ${run.status === "complete" || i < idx ? "border-primary/40 bg-primary/10 text-primary" : i === idx ? "border-primary bg-primary text-primary-foreground" : "border-border text-muted-foreground"}`}>
                      {(run.status === "complete" || i < idx) && <Check size={10} className="inline mr-1" />}{LABEL[s]}
                    </span>{i < 2 && <span className="text-muted-foreground">→</span>}
                  </div>
                ))}
                <span className="ml-auto text-muted-foreground">checkpoints: {run.checkpointer ?? "?"}</span>
              </div>

              {run.status === "complete" && (
                <div className={card}>All three stages approved. <Link className="text-primary hover:underline" to="/export">Export</Link> or <Link className="text-primary hover:underline" to="/publish">publish</Link> the video.</div>
              )}
              {run.status === "stopped" && <div className={card}>Run stopped. Your versions are kept on the project's Versions page.</div>}

              {run.status === "awaiting_review" && (
                <div className={`${card} flex flex-col gap-3`}>
                  <h2 className="text-sm font-semibold">Review: {LABEL[run.stage]}</h2>

                  {run.stage === "script" && (
                    <>
                      {out.safety_notice && <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-500">{out.safety_notice}</div>}
                      <textarea className={input} rows={9} value={edited} onChange={(e) => setEdited(e.target.value)} />
                      <p className="text-xs text-muted-foreground">{String(out.word_count ?? "")} words · edit the text directly, or write notes below to have it rewritten.</p>
                      {!!out.fact_check?.length && <p className="text-xs text-muted-foreground">Check before you publish: numbers the AI wrote that nobody supplied: {out.fact_check.join(", ")}.</p>}
                      <p className="text-xs font-medium">Opening hook</p>
                      {(out.hooks ?? []).map((h: string, i: number) => (
                        <label key={i} className="flex items-start gap-2 text-sm"><input type="radio" checked={hook === i} onChange={() => setHook(i)} className="mt-1" />{h}</label>
                      ))}
                    </>
                  )}

                  {run.stage === "voice" && (
                    <>
                      <p className="text-sm">Voiceover generated ({String(out.words ?? "")} words). Listen to it on the <Link className="text-primary hover:underline" to="/voice">Voice page</Link>, or change the settings and regenerate.</p>
                      <div className="grid grid-cols-3 gap-3">
                        <select className={input} value={voiceTone} onChange={(e) => setVoiceTone(e.target.value)}>{["casual", "formal", "energetic"].map((s) => <option key={s}>{s}</option>)}</select>
                        <select className={input} value={gender} onChange={(e) => setGender(e.target.value)}>{["female", "male"].map((s) => <option key={s}>{s}</option>)}</select>
                        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={music} onChange={(e) => setMusic(e.target.checked)} /> Background music</label>
                      </div>
                    </>
                  )}

                  {run.stage === "assembly" && (
                    <>
                      <p className="text-sm flex items-center gap-2">
                        {renderStatus === "complete" ? <><Check size={14} className="text-primary" /> The video is ready. Watch it on the <Link className="text-primary hover:underline" to="/video">Video page</Link>.</>
                          : renderStatus === "failed" ? "The render failed. Send it back to try again."
                          : <><Loader2 size={14} className="animate-spin" /> Rendering the video (about 3 minutes)…</>}
                      </p>
                      <select className={input} value={captionStyle} onChange={(e) => setCaptionStyle(e.target.value)}><option value="bold">Bold word-by-word captions</option><option value="classic">Classic captions</option></select>
                    </>
                  )}

                  <textarea className={input} rows={2} placeholder="Notes for a rewrite (optional)" value={feedback} onChange={(e) => setFeedback(e.target.value)} />
                  <div className="flex flex-wrap gap-2">
                    <button disabled={!!busy || (run.stage === "assembly" && renderStatus !== "complete")} onClick={() => resume("approve", { settings: settingsFor() })} className={`${btn} bg-primary text-primary-foreground`}>
                      {busy === "approve" ? <Loader2 size={13} className="animate-spin" /> : <Check size={13} />} Approve and continue
                    </button>
                    <button disabled={!!busy} onClick={() => resume("revise", { feedback, settings: settingsFor(), ...(run.stage === "script" && edited && edited !== out.script ? { script_text: edited } : {}) })} className={`${btn} border border-border bg-card`}>
                      {busy === "revise" ? <Loader2 size={13} className="animate-spin" /> : <RefreshCw size={13} />} {run.stage === "script" && edited !== out.script ? "Use my edited text" : "Redo this stage"}
                    </button>
                    {idx > 0 && STAGES.slice(0, idx).map((s) => (
                      <button key={s} disabled={!!busy} onClick={() => resume("goto", { goto_stage: s, feedback })} className={`${btn} border border-border bg-card`}><ArrowLeft size={13} /> Back to {LABEL[s]}</button>
                    ))}
                    <button disabled={!!busy} onClick={() => resume("stop")} className={`${btn} border border-border bg-card text-muted-foreground`}><Square size={12} /> Stop</button>
                  </div>
                </div>
              )}

              {run.history.length > 0 && (
                <div className="text-xs text-muted-foreground">
                  History: {run.history.map((h, i) => <span key={i}>{i > 0 && " · "}{LABEL[h.stage as Stage] ?? h.stage}: {h.action}{h.feedback ? ` ("${h.feedback.slice(0, 40)}")` : ""}</span>)}
                </div>
              )}
              <button onClick={() => setRun(null)} className="self-start text-xs text-muted-foreground hover:text-foreground">Start a new run</button>
            </>
          )}
        </div>
      </div>
    </DashboardLayout>
  );
};

export default GuidedPipeline;
