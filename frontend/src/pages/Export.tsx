import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Crop, Loader2, Download, Image as ImageIcon, FolderOpen, Sparkles, FileText, Music, Film, Send, ArrowRight, CheckCircle2, Captions, AlignStartVertical, AlignCenterVertical, AlignEndVertical, Layers } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { PageHeader } from "@/components/PageHeader";
import { PipelineStepper } from "@/components/PipelineStepper";
import { apiFetch, apiFetchBlob } from "@/lib/apiClient";
import { getCurrentProject, updateCurrentProject } from "@/lib/projectStore";
import { PlatformToggle } from "@/components/PlatformToggle";
import { parseSrt, serializeSrt, type Cue } from "@/lib/srt";
import { printScriptAsPdf } from "@/lib/printScript";

const cardClass = "rounded-xl border border-border bg-card p-5";
const inputClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary";

interface ArtifactSummary {
  id: string;
  stage: string;
  type: "script" | "voice" | "video" | "thumbnail";
  version_number: number;
  platform?: string | null;
}

interface ExportTaskStatus {
  task_id: string;
  status: "PENDING" | "STARTED" | "SUCCESS" | "FAILURE";
  artifact_id?: string | null;
  error?: string | null;
}

// Clipify only publishes to YouTube and Facebook (see Publish) — these labels
// lead with the shape, not a platform, so picking "Square" doesn't read as a
// promise this exports straight to an Instagram feed. "Instagram-style" is
// just naming the aspect ratio by its most recognizable convention.
// "9:16" (the untouched full frame) is listed first and is the default
// selection — captions are burned in at the top/bottom edges of that full
// frame, and the 1:1/16:9 crops below cut into those edges (a centered
// square crop of a 1080x1920 frame only keeps the vertical middle third),
// so previewing a crop by default was making correctly-applied captions
// look like they'd vanished. Only "Export & Download" actually re-encodes
// a cropped variant — picking "Full size" just previews the real output.
const ASPECT_LABELS: Record<string, string> = {
  "9:16": "Full size (9:16, as generated)",
  "1:1": "Square (1:1, Instagram-style)",
  "16:9": "Landscape (16:9, YouTube)",
};
// CSS aspect-ratio values, matching the backend's EXPORT_ASPECT_FILTERS crop targets.
// Where each preset lands on the full frame (% from top), so the drag handle
// starts where the burned-in captions actually are.
const PRESET_Y: Record<"top" | "middle" | "bottom", number> = { top: 8, middle: 50, bottom: 87 };
const ASPECT_CSS: Record<string, string> = { "9:16": "9 / 16", "1:1": "1 / 1", "16:9": "16 / 9" };
// Short forms for the three-way button row — ASPECT_LABELS' fuller text is
// used for the preview heading instead, where there's only one at a time.
const ASPECT_SHORT_LABELS: Record<string, string> = { "9:16": "Full (9:16)", "1:1": "Square (1:1)", "16:9": "Landscape (16:9)" };

const Export = () => {
  const project = getCurrentProject();
  const [aspectRatio, setAspectRatio] = useState("9:16");
  const [exporting, setExporting] = useState(false);
  const [exportStatus, setExportStatus] = useState<ExportTaskStatus | null>(null);
  const [exportError, setExportError] = useState("");
  const [exportedUrl, setExportedUrl] = useState("");
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const [prompt, setPrompt] = useState("");
  const [thumbLoading, setThumbLoading] = useState(false);
  const [thumbUrl, setThumbUrl] = useState("");
  // The thumbnail currently attached to the video preview, and whether the
  // video has started playing (the cover only shows until then).
  const [activeThumbId, setActiveThumbId] = useState<string | null>(null);
  const [videoStarted, setVideoStarted] = useState(false);
  const previewVideoRef = useRef<HTMLVideoElement | null>(null);
  const [thumbError, setThumbError] = useState("");
  const [candidates, setCandidates] = useState<{ artifactId: string; url: string; source: string; recommended?: boolean; score?: number | null; relevance?: number | null }[]>([]);
  const [selectingId, setSelectingId] = useState<string | null>(null);

  // Captions editor — loaded from the assembled video's own saved SRT
  // (assemble_video keeps it in metadata_json specifically for this), edited
  // per-cue, and re-burned via /export/recaption without re-transcribing.
  const [cues, setCues] = useState<Cue[]>([]);
  const [captionStyle, setCaptionStyle] = useState<"bold" | "classic">("bold");
  const [captionPosition, setCaptionPosition] = useState<"top" | "middle" | "bottom">("bottom");
  // Dragged vertical position (% from the top of the full frame). null = use
  // the top/middle/bottom preset; picking a preset button clears it.
  const [captionY, setCaptionY] = useState<number | null>(null);
  const previewFrameRef = useRef<HTMLDivElement>(null);
  const [captionFont, setCaptionFont] = useState("");
  const [captionFontSize, setCaptionFontSize] = useState<number | "">("");
  const [captionFonts, setCaptionFonts] = useState<string[]>([]);
  const [captionsLoading, setCaptionsLoading] = useState(false);
  const [captionsError, setCaptionsError] = useState("");
  const [savingCaptions, setSavingCaptions] = useState(false);
  const [captionsSaved, setCaptionsSaved] = useState(false);
  const captionsPollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // The actual assembled video, previewed here (not just described) so
  // choosing a cross-posting format or writing a thumbnail prompt is
  // informed by what's actually in the reel, not a blind guess.
  const [sourceUrl, setSourceUrl] = useState("");
  const [sourceLoading, setSourceLoading] = useState(true);
  const isDual = project?.projectPlatform === "both";
  const [platform, setPlatform] = useState<string>(() => project?.activePlatform ?? "youtube");

  useEffect(() => () => { if (pollRef.current) clearInterval(pollRef.current); }, []);

  useEffect(() => {
    if (!project?.projectId) { setSourceLoading(false); return; }
    setSourceLoading(true);
    setSourceUrl("");
    apiFetch<ArtifactSummary[]>(`/projects/${project.projectId}/versions`)
      .then(async (versions) => {
        const latest = versions
          .filter((a) => a.type === "video" && a.stage === "assembly" && (!isDual || !a.platform || a.platform === platform))
          .sort((a, b) => b.version_number - a.version_number)[0];
        if (!latest) return;
        const blob = await apiFetchBlob(`/projects/${project.projectId}/versions/${latest.id}/download`);
        setSourceUrl(URL.createObjectURL(blob));
      })
      .catch(() => { /* no assembled video yet — the "no assembled video" banner below covers this */ })
      .finally(() => setSourceLoading(false));
    // Re-runs when the platform toggle changes, same reasoning as Script/Voice.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [project?.projectId, platform]);

  // The already-selected thumbnail (from a previous visit), so the preview
  // below shows the video exactly as it'll be uploaded — poster image and
  // all — the moment the page loads, not only right after picking one.
  useEffect(() => {
    if (!project?.projectId) { setThumbUrl(""); return; }
    // The one the server will publish (the last one picked, from any run), not merely the highest version number.
    const q = new URLSearchParams({ project_id: project.projectId, ...(isDual && platform ? { platform } : {}) });
    apiFetch<{ artifact_id: string | null }>(`/export/thumbnail/current?${q}`)
      .then(async (cur) => {
        if (!cur.artifact_id) { setThumbUrl(""); return; }
        const blob = await apiFetchBlob(`/projects/${project.projectId}/versions/${cur.artifact_id}/download`);
        setThumbUrl(URL.createObjectURL(blob));
        setActiveThumbId(cur.artifact_id);
      })
      .catch(() => setThumbUrl("")); // no thumbnail generated yet — fine, preview just plays without a poster
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [project?.projectId, platform]);

  useEffect(() => {
    if (!project?.projectId) { setCues([]); return; }
    setCaptionsLoading(true);
    setCaptionsError("");
    // Deliberately NOT resetting captionsSaved here — this effect also
    // re-runs right after a successful save (sourceUrl changes to the new
    // version), and resetting it there would clear the confirmation before
    // it's even visible. Real edits already clear it via each field's
    // onChange below.
    apiFetch<{
      srt_text: string; caption_style: "bold" | "classic"; caption_position: "top" | "middle" | "bottom";
      caption_font: string; caption_font_size: number; caption_y: number | null; fonts: string[];
    }>(
      `/export/captions?project_id=${project.projectId}&platform=${platform}`
    )
      .then((res) => {
        setCues(parseSrt(res.srt_text));
        setCaptionStyle(res.caption_style);
        setCaptionPosition(res.caption_position);
        setCaptionY(res.caption_y ?? null);
        setCaptionFont(res.caption_font);
        setCaptionFontSize(res.caption_font_size);
        setCaptionFonts(res.fonts);
      })
      .catch(() => setCues([])) // no assembled video yet, or it predates caption editing — the empty state below covers both
      .finally(() => setCaptionsLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [project?.projectId, platform, sourceUrl]);

  useEffect(() => () => { if (captionsPollRef.current) clearInterval(captionsPollRef.current); }, []);

  const pollRecaptionTask = (taskId: string) => {
    captionsPollRef.current = setInterval(async () => {
      try {
        const s = await apiFetch<ExportTaskStatus>(`/export/task/${taskId}/status`);
        if (s.status === "SUCCESS" || s.status === "FAILURE") {
          if (captionsPollRef.current) clearInterval(captionsPollRef.current);
          setSavingCaptions(false);
          if (s.status === "SUCCESS") {
            setCaptionsSaved(true);
            // The corrected video is now the latest "assembly" artifact —
            // refresh the preview above so it reflects the fix immediately.
            if (project?.projectId && s.artifact_id) {
              const blob = await apiFetchBlob(`/projects/${project.projectId}/versions/${s.artifact_id}/download`);
              setSourceUrl(URL.createObjectURL(blob));
            }
          } else {
            setCaptionsError(s.error || "Could not save caption changes");
          }
        }
      } catch (e: unknown) { console.error(e); }
    }, 3000);
  };

  const saveCaptions = async () => {
    if (!project?.projectId || cues.length === 0) return;
    setSavingCaptions(true);
    setCaptionsError("");
    setCaptionsSaved(false);
    try {
      const res = await apiFetch<{ task_id: string; status: string }>("/export/recaption", {
        method: "POST",
        body: JSON.stringify({
          project_id: project.projectId, srt_text: serializeSrt(cues),
          caption_style: captionStyle, caption_position: captionPosition,
          caption_font: captionFont || null, caption_font_size: captionFontSize || null, caption_y: captionY, platform,
        }),
      });
      pollRecaptionTask(res.task_id);
    } catch (e: unknown) {
      setSavingCaptions(false);
      setCaptionsError(e instanceof Error ? e.message : "Could not save caption changes");
    }
  };

  const changePlatform = (p: string) => {
    setPlatform(p);
    updateCurrentProject({ activePlatform: p as "youtube" | "facebook" });
    setThumbUrl("");
    setPrompt("");
    setCandidates([]);
    setExportedUrl("");
    setExportStatus(null);
  };

  const pollExportTask = async (taskId: string) => {
    try {
      const s = await apiFetch<ExportTaskStatus>(`/export/task/${taskId}/status`);
      setExportStatus(s);
      if (s.status === "SUCCESS" || s.status === "FAILURE") {
        if (pollRef.current) clearInterval(pollRef.current);
        if (s.status === "SUCCESS" && s.artifact_id && project?.projectId) {
          try {
            // One click, one result: the user already picked the frame/aspect
            // ratio in the preview above, so exporting should hand back a
            // finished download, not a second video player with its own
            // separate download button to find and click.
            const blob = await apiFetchBlob(`/projects/${project.projectId}/versions/${s.artifact_id}/download`);
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = `clipify-${aspectRatio.replace(":", "x")}.mp4`;
            document.body.appendChild(a);
            a.click();
            a.remove();
            setExportedUrl(url);
          } catch { /* the "Download again" button below still works as a fallback */ }
        }
      }
    } catch (e: unknown) { console.error(e); }
  };

  const handleExportVariant = async () => {
    if (!project?.projectId) { setExportError("Open a project with an assembled video first."); return; }
    setExportError("");
    setExportStatus(null);
    setExportedUrl("");
    setExporting(true);
    try {
      const res = await apiFetch<{ task_id: string; status: string }>("/export/video-variant", {
        method: "POST",
        body: JSON.stringify({ project_id: project.projectId, aspect_ratio: aspectRatio, platform }),
      });
      setExportStatus({ task_id: res.task_id, status: "PENDING" });
      pollRef.current = setInterval(() => pollExportTask(res.task_id), 3000);
    } catch (e: unknown) {
      setExportError(e instanceof Error ? e.message : "Could not start export");
    } finally {
      setExporting(false);
    }
  };

  const handleDownloadExport = async () => {
    if (!project?.projectId || !exportStatus?.artifact_id) return;
    try {
      const blob = await apiFetchBlob(`/projects/${project.projectId}/versions/${exportStatus.artifact_id}/download`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `clipify-${aspectRatio.replace(":", "x")}.mp4`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e: unknown) {
      setExportError(e instanceof Error ? e.message : "Could not download export");
    }
  };

  const handleGenerateThumbnail = async () => {
    if (!project?.projectId) { setThumbError("Open a project first."); return; }
    setThumbError("");
    setThumbUrl("");
    setCandidates([]);
    setThumbLoading(true);
    try {
      // A few real frames from different points in the video, plus one
      // genuinely AI-generated background — a fixed single frame is a coin
      // flip on whether it's actually relevant. Leaving the prompt blank
      // lets the backend write a title from the script itself (Groq); the
      // resolved title is filled back in so it's visible and editable.
      const res = await apiFetch<{ candidates: { artifact_id: string; storage_url: string; source: string; recommended?: boolean; score?: number | null; relevance?: number | null }[]; title: string }>(
        "/export/thumbnail/candidates",
        { method: "POST", body: JSON.stringify({ project_id: project.projectId, prompt, script_text: project.script ?? "", platform }) }
      );
      setPrompt(res.title);
      const loaded = await Promise.all(
        res.candidates.map(async (c) => {
          const blob = await apiFetchBlob(`/projects/${project.projectId}/versions/${c.artifact_id}/download`);
          return { artifactId: c.artifact_id, url: URL.createObjectURL(blob), source: c.source, recommended: c.recommended, score: c.score, relevance: c.relevance };
        })
      );
      setCandidates(loaded);
      // Attach the first one straight away so it shows on the video above;
      // tapping another swaps it.
      const first = loaded.find((c) => c.recommended) ?? loaded[0];
      if (first) void selectCandidate(first.artifactId, loaded, false);
    } catch (e: unknown) {
      setThumbError(e instanceof Error ? e.message : "Could not generate thumbnail candidates");
    } finally {
      setThumbLoading(false);
    }
  };

  const THUMB_STYLES: { key: string; label: string; hint: string }[] = [
    { key: "story", label: "Realistic scene (best)", hint: "One realistic photo of your topic: a person reacting to it in its real place, with 2-4 big words" },
    { key: "scene", label: "Topic picture only", hint: "A picture of what the video is about with the headline over it, no person" },
    { key: "reaction", label: "Face + headline", hint: "A big expressive face on one side, the headline on the other" },
    { key: "duo", label: "Versus (two sides)", hint: "Two people facing each other with a title badge between: for X vs Y videos" },
    { key: "bignumber", label: "Big number", hint: "A huge number or short hook beside a person: for lists, money, stats" },
    { key: "photo", label: "Real photo cutout", hint: "A real stock person who fits the topic, cut out over a topic background (no AI)" },
  ];
  const [thumbStyle, setThumbStyle] = useState("story");

  const handleGenerateStyled = async () => {
    if (!project?.projectId) return;
    setThumbError("");
    setThumbLoading(true);
    try {
      const res = await apiFetch<{ candidates: { artifact_id: string; storage_url: string; source: string; recommended?: boolean; score?: number | null; relevance?: number | null }[]; title: string }>(
        "/export/thumbnail/styled",
        { method: "POST", body: JSON.stringify({ project_id: project.projectId, style: thumbStyle, prompt, script_text: project.script ?? "", platform }) }
      );
      setPrompt(res.title);
      const loaded = await Promise.all(
        res.candidates.map(async (c) => {
          const blob = await apiFetchBlob(`/projects/${project.projectId}/versions/${c.artifact_id}/download`);
          return { artifactId: c.artifact_id, url: URL.createObjectURL(blob), source: c.source, recommended: c.recommended, score: c.score, relevance: c.relevance };
        })
      );
      setCandidates(loaded);
      const first = loaded.find((c) => c.recommended) ?? loaded[0];
      if (first) void selectCandidate(first.artifactId, loaded, false);
    } catch (e: unknown) {
      setThumbError(e instanceof Error ? e.message : "Could not generate styled thumbnails");
    } finally {
      setThumbLoading(false);
    }
  };

  const selectCandidate = async (artifactId: string, list: typeof candidates = candidates, manual = true) => {
    if (!project?.projectId) return;
    // Show it on the video immediately; the save below makes it stick.
    const picked = list.find((c) => c.artifactId === artifactId);
    if (picked) { setThumbUrl(picked.url); setActiveThumbId(artifactId); setVideoStarted(false); previewVideoRef.current?.pause(); }
    setSelectingId(artifactId);
    setThumbSaved(false);
    // Picks are sent one after another, so the last click always wins (the automatic first pick could otherwise land after it).
    const send = selectQueue.current.then(() => apiFetch("/export/thumbnail/select", {
      method: "POST",
      body: JSON.stringify({ project_id: project.projectId, artifact_id: artifactId, manual }),
    }));
    selectQueue.current = send.catch(() => undefined);
    try {
      await send;
      setThumbSaved(true);
    } catch (e: unknown) {
      setThumbError(e instanceof Error ? e.message : "Could not save this thumbnail. Tap it again.");
    } finally {
      setSelectingId((cur) => (cur === artifactId ? null : cur));
    }
  };
  const selectQueue = useRef<Promise<unknown>>(Promise.resolve());
  const [thumbSaved, setThumbSaved] = useState(false);

  const [shareUrl, setShareUrl] = useState("");
  const createShare = async () => {
    if (!project?.projectId) return;
    try {
      const r = await apiFetch<{ token: string; expires_in_days: number }>(`/share/project/${project.projectId}`, { method: "POST" });
      const url = `${window.location.origin}/share/${r.token}`;
      setShareUrl(url);
      try { await navigator.clipboard.writeText(url); } catch { /* the link is shown anyway */ }
    } catch (e: unknown) {
      setExportError(e instanceof Error ? e.message : "Could not create a share link");
    }
  };
  const revokeShare = async () => {
    if (!project?.projectId) return;
    try { await apiFetch(`/share/project/${project.projectId}`, { method: "DELETE" }); setShareUrl(""); }
    catch (e: unknown) { setExportError(e instanceof Error ? e.message : "Could not revoke the link"); }
  };

  const downloadScriptPdf = async () => {
    if (!project?.projectId) return;
    try {
      const versions = await apiFetch<ArtifactSummary[]>(`/projects/${project.projectId}/versions`);
      const latest = versions
        .filter((a) => a.type === "script" && (!isDual || !a.platform || a.platform === platform))
        .sort((a, b) => b.version_number - a.version_number)[0];
      if (!latest) { setExportError("No script generated yet for this project."); return; }
      const blob = await apiFetchBlob(`/projects/${project.projectId}/versions/${latest.id}/download`);
      printScriptAsPdf(project.topic || "Script", await blob.text());
    } catch (e: unknown) {
      setExportError(e instanceof Error ? e.message : "Could not open the PDF view");
    }
  };

  const downloadLatest = async (type: "script" | "voice") => {
    if (!project?.projectId) return;
    try {
      const versions = await apiFetch<ArtifactSummary[]>(`/projects/${project.projectId}/versions`);
      const latest = versions
        .filter((a) => a.type === type && (!isDual || !a.platform || a.platform === platform))
        .sort((a, b) => b.version_number - a.version_number)[0];
      if (!latest) { setExportError(`No ${type} generated yet for this project.`); return; }
      const blob = await apiFetchBlob(`/projects/${project.projectId}/versions/${latest.id}/download`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = type === "script" ? "clipify-script.txt" : "clipify-voiceover.mp3";
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e: unknown) {
      setExportError(e instanceof Error ? e.message : `Could not download ${type}`);
    }
  };

  return (
    <DashboardLayout>
      <div className="flex h-full flex-col">
        <PageHeader
          icon={Crop}
          title="Export"
          subtitle="Cross-posting formats, a thumbnail, and the raw script/audio"
          stepper={<PipelineStepper current="export" />}
          actions={
            <>
              {isDual && <PlatformToggle value={platform as "youtube" | "facebook"} onChange={changePlatform} />}
              <Link to="/publish" className="flex items-center gap-1.5 rounded-lg bg-primary px-3 py-2 text-xs font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all">
                <Send size={12} /> Continue to Publish <ArrowRight size={12} />
              </Link>
            </>
          }
        />

        <div className="flex-1 overflow-y-auto px-6 py-5 animate-in fade-in slide-in-from-bottom-1 duration-300">
          {!project?.projectId && (
            <div className="mb-4 rounded-lg border border-primary/30 bg-primary/5 p-3.5 text-sm text-foreground flex items-center gap-3">
              <FolderOpen size={16} className="text-primary shrink-0" />
              <span>No project selected. <Link to="/projects" className="text-primary hover:underline ml-1">Open one</Link> first.</span>
            </div>
          )}

          {project?.projectId && !sourceLoading && !sourceUrl && (
            <div className="mb-4 rounded-lg border border-primary/30 bg-primary/5 p-3.5 text-sm text-foreground flex items-center gap-3">
              <FolderOpen size={16} className="text-primary shrink-0" />
              This project has no assembled video yet. <Link to="/video" className="text-primary hover:underline ml-1">Assemble one</Link> first.
            </div>
          )}

          {shareUrl && (
            <div className="mb-3 rounded-lg border border-primary/30 bg-primary/5 p-3 text-xs text-foreground flex flex-wrap items-center gap-2">
              <span>Link copied. Anyone with it can view the script and video for 14 days (it shows nothing else):</span>
              <code className="rounded bg-secondary px-2 py-1 break-all">{shareUrl}</code>
              <button onClick={revokeShare} className="text-primary hover:underline">Revoke</button>
            </div>
          )}
          {project?.projectId && (
            <div className="mb-4 flex flex-wrap gap-2">
              <button onClick={() => downloadLatest("script")} className="flex items-center gap-1.5 rounded-lg border border-border bg-card px-3 py-2 text-xs text-foreground hover:bg-secondary active:scale-95 transition-all">
                <FileText size={12} /> Download Script
              </button>
              <button onClick={downloadScriptPdf} className="flex items-center gap-1.5 rounded-lg border border-border bg-card px-3 py-2 text-xs text-foreground hover:bg-secondary active:scale-95 transition-all">
                <FileText size={12} /> Script as PDF
              </button>
              <button onClick={createShare} className="flex items-center gap-1.5 rounded-lg border border-border bg-card px-3 py-2 text-xs text-foreground hover:bg-secondary active:scale-95 transition-all">
                <Send size={12} /> Share link (read-only)
              </button>
              <button onClick={() => downloadLatest("voice")} className="flex items-center gap-1.5 rounded-lg border border-border bg-card px-3 py-2 text-xs text-foreground hover:bg-secondary active:scale-95 transition-all">
                <Music size={12} /> Download Audio
              </button>
            </div>
          )}

          {/* Preview — shown once so both the format picker and the thumbnail
              prompt below are informed by what's actually in the reel. The
              frame live-crops to the selected aspect ratio via CSS
              object-fit: cover, matching the backend's center-crop exactly,
              so switching formats previews the real result with no
              server round-trip. */}
          {(sourceLoading || sourceUrl) && (
            <div className={`${cardClass} border-t-2 border-t-primary/50 mb-4`}>
              <div className="flex items-center gap-3 mb-4">
                <div className="rounded-lg bg-primary/10 p-2 text-primary"><Film size={16} /></div>
                <h2 className="text-sm font-semibold">Preview — as {ASPECT_LABELS[aspectRatio]}</h2>
                {thumbUrl && (
                  <span className="flex items-center gap-1 rounded-full bg-primary/10 px-2 py-0.5 text-[10px] font-medium text-primary">
                    <ImageIcon size={10} /> With thumbnail
                  </span>
                )}
              </div>
              {sourceLoading ? (
                <div className="h-64 w-full max-w-xs mx-auto rounded-lg bg-secondary animate-pulse" />
              ) : (
                <div
                  ref={previewFrameRef}
                  className="relative mx-auto max-w-xs overflow-hidden rounded-lg border border-border bg-black"
                  style={{ aspectRatio: ASPECT_CSS[aspectRatio] }}
                >
                  {/* poster = the selected thumbnail, so this shows exactly
                      what viewers see before pressing play — the same cover
                      image that ships with the upload, not just the video's
                      own first frame. */}
                  <video
                    ref={previewVideoRef}
                    src={sourceUrl}
                    controls
                    poster={thumbUrl || undefined}
                    onPlay={() => setVideoStarted(true)}
                    className="h-full w-full object-cover"
                  />
                  {/* The chosen thumbnail as the cover (until play), shown
                      whole — a 16:9 thumbnail in a 9:16 frame would
                      otherwise be cropped to its middle. */}
                  {thumbUrl && !videoStarted && (
                    <button
                      type="button"
                      aria-label="Play video"
                      onClick={() => { void previewVideoRef.current?.play(); }}
                      className="absolute inset-0 overflow-hidden bg-black"
                    >
                      <img src={thumbUrl} alt="" aria-hidden className="absolute inset-0 h-full w-full scale-110 object-cover opacity-60 blur-xl" />
                      <img src={thumbUrl} alt="Thumbnail on the video" className="relative h-full w-full object-contain" />
                      <span className="absolute bottom-3 right-3 rounded-full bg-black/60 px-2 py-0.5 text-[10px] font-medium text-white">Thumbnail — tap to play</span>
                    </button>
                  )}
                  {/* Drag handle — only on the full 9:16 frame, where preview
                      pixels map 1:1 onto the burned-in caption canvas. The
                      other crops hide part of the frame, so a drag there
                      would not mean what it shows. */}
                  {aspectRatio === "9:16" && cues.length > 0 && (
                    <div
                      role="slider"
                      aria-label="Caption vertical position"
                      aria-valuemin={5}
                      aria-valuemax={95}
                      aria-valuenow={Math.round(captionY ?? PRESET_Y[captionPosition])}
                      tabIndex={0}
                      onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); }}
                      onPointerMove={(e) => {
                        if (!e.currentTarget.hasPointerCapture(e.pointerId)) return;
                        const rect = previewFrameRef.current?.getBoundingClientRect();
                        if (!rect) return;
                        setCaptionY(Math.min(95, Math.max(5, ((e.clientY - rect.top) / rect.height) * 100)));
                        setCaptionsSaved(false);
                      }}
                      onKeyDown={(e) => {
                        if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
                        e.preventDefault();
                        setCaptionY(Math.min(95, Math.max(5, (captionY ?? PRESET_Y[captionPosition]) + (e.key === "ArrowUp" ? -1 : 1))));
                        setCaptionsSaved(false);
                      }}
                      className="absolute left-1/2 -translate-x-1/2 -translate-y-1/2 cursor-grab touch-none select-none rounded-md border-2 border-dashed border-primary bg-black/40 px-3 py-1 text-xs font-bold text-white active:cursor-grabbing"
                      style={{ top: `${captionY ?? PRESET_Y[captionPosition]}%` }}
                    >
                      ↕ Drag captions
                    </div>
                  )}
                </div>
              )}
              {thumbUrl && (
                <p className="mt-2 text-center text-[11px] text-muted-foreground">Shown with the thumbnail attached, exactly as it will upload.</p>
              )}
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {/* Aspect ratio export */}
            <div className={`${cardClass} border-t-2 border-t-primary/50`}>
              <div className="flex items-center gap-3 mb-4">
                <div className="rounded-lg bg-primary/10 p-2 text-primary"><Crop size={16} /></div>
                <h2 className="text-sm font-semibold">Cross-posting format</h2>
              </div>
              <div className="flex gap-2 mb-4">
                {Object.entries(ASPECT_SHORT_LABELS).map(([ratio, label]) => (
                  <button
                    key={ratio}
                    onClick={() => setAspectRatio(ratio)}
                    className={`flex-1 rounded-lg px-3 py-2 text-xs font-medium transition-colors
                      ${aspectRatio === ratio ? "opt opt-on" : "opt"}`}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <button
                onClick={handleExportVariant}
                disabled={exporting || exportStatus?.status === "PENDING" || exportStatus?.status === "STARTED"}
                className="w-full flex items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all disabled:opacity-50"
              >
                {exporting || exportStatus?.status === "PENDING" || exportStatus?.status === "STARTED"
                  ? <><Loader2 size={14} className="animate-spin" /> Re-encoding…</>
                  : <><Crop size={14} /> Export {aspectRatio} & Download</>}
              </button>
              {exportStatus?.status === "SUCCESS" && (
                <div className="mt-3 flex items-center justify-between gap-3 rounded-lg border border-primary/30 bg-primary/5 px-3.5 py-2.5">
                  <span className="flex items-center gap-1.5 text-xs font-medium text-primary">
                    <CheckCircle2 size={14} /> {aspectRatio} download started
                  </span>
                  {exportedUrl && (
                    <button onClick={handleDownloadExport} className="flex items-center gap-1.5 text-xs text-muted-foreground hover:text-primary transition-colors shrink-0">
                      <Download size={12} /> Download again
                    </button>
                  )}
                </div>
              )}
              {exportStatus?.status === "FAILURE" && (
                <p className="mt-3 text-xs text-red-400">{exportStatus.error}</p>
              )}
            </div>

            {/* Thumbnail */}
            <div className={`${cardClass} border-t-2 border-t-primary/50`}>
              <div className="flex items-center gap-3 mb-4">
                <div className="rounded-lg bg-primary/10 p-2 text-primary"><ImageIcon size={16} /></div>
                <h2 className="text-sm font-semibold">Thumbnail</h2>
              </div>
              <input
                className={inputClass}
                value={prompt}
                onChange={(e) => {
                  setPrompt(e.target.value);
                  // Otherwise an edited prompt still shows the previous
                  // generation's image underneath it, reading as "my new
                  // text didn't do anything" until Generate is clicked again.
                  setThumbUrl("");
                  setCandidates([]);
                }}
                placeholder="What should it show? e.g. a red jerrycan — or leave blank to use your script"
              />
              <p className="mt-1.5 text-[11px] text-muted-foreground">
                What you type is pictured as a real photo, and its words go on the thumbnail. Write “cartoon” or “3D” if you want that look.
              </p>
              <button
                onClick={handleGenerateThumbnail}
                disabled={thumbLoading}
                className="mt-3 w-full flex items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all disabled:opacity-50"
              >
                {thumbLoading ? <><Loader2 size={14} className="animate-spin" /> Generating options…</> : <><Sparkles size={14} /> Generate Thumbnail</>}
              </button>
              <div className="mt-4 border-t border-border pt-4">
                <p className="mb-2 text-xs font-medium text-muted-foreground">Or pick a style — realistic, made for your topic</p>
                <div className="grid grid-cols-2 gap-2">
                  {THUMB_STYLES.map((s) => (
                    <button
                      key={s.key}
                      onClick={() => setThumbStyle(s.key)}
                      title={s.hint}
                      aria-pressed={thumbStyle === s.key}
                      className={`relative rounded-lg px-3 py-2 text-left text-xs transition-all ${thumbStyle === s.key ? "opt opt-on" : "opt-card text-muted-foreground"}`}
                    >
                      {thumbStyle === s.key && <CheckCircle2 size={15} className="absolute right-2 top-2" />}
                      <span className={`block pr-5 font-bold ${thumbStyle === s.key ? "" : "text-foreground"}`}>{s.label}</span>
                      <span className={`block leading-snug ${thumbStyle === s.key ? "opacity-90" : ""}`}>{s.hint}</span>
                    </button>
                  ))}
                </div>
                <button
                  onClick={handleGenerateStyled}
                  disabled={thumbLoading}
                  className="mt-3 w-full flex items-center justify-center gap-2 rounded-lg bg-secondary px-4 py-2.5 text-sm font-semibold text-foreground hover:bg-secondary/80 active:scale-95 transition-all disabled:opacity-50"
                >
                  {thumbLoading ? <><Loader2 size={14} className="animate-spin" /> Generating…</> : <><Sparkles size={14} /> Generate in this style</>}
                </button>
                <Link to={`/studio?topic=${encodeURIComponent(prompt || project?.topic || "")}`}
                  className="mt-2 flex items-center justify-center gap-1.5 rounded-lg border-2 border-primary/40 px-4 py-2 text-xs font-semibold text-primary hover:bg-primary/10">
                  <Layers size={13} /> Make it with layers in the Thumbnail Studio (move the person, change the words)
                </Link>
              </div>
              {thumbError && <p className="mt-3 text-xs text-red-400">{thumbError}</p>}
              {candidates.length > 0 && (
                <div className="mt-4">
                  <p className="mb-1 text-xs font-semibold text-foreground">Tap the one you want. It is saved straight away and goes out with your video.</p>
                  {thumbSaved && !selectingId && <p className="mb-1 flex items-center gap-1 text-xs font-semibold text-emerald-600"><CheckCircle2 size={13} /> Thumbnail saved for this project</p>}
                  <p className="text-[11px] text-muted-foreground mb-2">“Best quality” means sharpest and easiest to read on a phone. It does not predict clicks, so choose with your own eye.</p>
                  <div className="grid grid-cols-4 gap-2">
                    {candidates.map((c) => (
                      <button
                        key={c.artifactId}
                        onClick={() => selectCandidate(c.artifactId)}
                        disabled={selectingId !== null}
                        className={`relative rounded-lg overflow-hidden border-[3px] hover:border-primary active:scale-95 transition-all disabled:opacity-50 ${activeThumbId === c.artifactId ? "border-primary ring-4 ring-primary/40 shadow-lg" : "border-primary/25"} ${c.source.startsWith("style:") ? "col-span-2" : ""}`}
                      >
                        <img src={c.url} alt="Thumbnail candidate" className={`w-full object-cover ${c.source.startsWith("style:") ? "aspect-video" : "aspect-square"}`} />
                        {c.recommended && (
                          <span className="absolute top-1 right-1 rounded bg-emerald-600 px-1.5 py-0.5 text-[10px] font-semibold text-white" title={c.relevance != null ? `Rank ${c.score ?? ""}/100: technical quality and match with the topic. Not a click prediction.` : `Technical quality ${c.score ?? ""}/100 (topic match could not be measured)`}>Best match</span>
                        )}
                        {c.relevance != null && (
                          <span className="absolute bottom-1 left-1 rounded bg-black/65 px-1.5 py-0.5 text-[10px] font-medium text-white" title="How well this picture matches the video's topic (0-100)">
                            On topic {Math.round(c.relevance)}
                          </span>
                        )}
                        {c.source === "ai" && (
                          <span className="absolute top-1 left-1 flex items-center gap-0.5 rounded bg-black/60 px-1.5 py-0.5 text-[10px] font-semibold text-white">
                            <Sparkles size={9} /> AI
                          </span>
                        )}
                        {c.source.startsWith("template:") && (
                          <span className="absolute top-1 left-1 rounded bg-black/60 px-1.5 py-0.5 text-[10px] font-semibold text-white">
                            {{ split: "Split", bignum: "Big hook", beforeafter: "Before/After" }[c.source.slice(9)] ?? "Layout"}
                          </span>
                        )}
                        {activeThumbId === c.artifactId && selectingId !== c.artifactId && (
                          <span className="absolute bottom-1 right-1 flex items-center gap-0.5 rounded bg-primary px-1.5 py-0.5 text-[10px] font-bold text-primary-foreground"><CheckCircle2 size={10} /> Chosen</span>
                        )}
                        {selectingId === c.artifactId && (
                          <span className="absolute inset-0 flex items-center justify-center bg-black/50">
                            <Loader2 size={16} className="animate-spin text-white" />
                          </span>
                        )}
                      </button>
                    ))}
                  </div>
                </div>
              )}
              {thumbUrl && (
                <img src={thumbUrl} alt="Selected thumbnail" className="mt-4 rounded-lg border border-border w-full max-h-40 object-cover" />
              )}
            </div>
          </div>

          {/* Captions editor — fixes a mis-heard word or moves captions off a
              face, re-burning onto the already-assembled video (recaption_video)
              instead of re-running the whole render. */}
          {project?.projectId && !captionsLoading && cues.length > 0 && (
            <div className={`${cardClass} border-t-2 border-t-primary/50 mt-4`}>
              <div className="flex items-center gap-3 mb-4">
                <div className="rounded-lg bg-primary/10 p-2 text-primary"><Captions size={16} /></div>
                <h2 className="text-sm font-semibold">Captions</h2>
                <span className="text-xs text-muted-foreground">Fix a typo, or move/restyle them — no re-render from scratch</span>
              </div>

              <div className="flex flex-wrap gap-4 mb-4">
                <div>
                  <p className="text-xs font-medium text-muted-foreground mb-1.5">Style</p>
                  <div className="flex gap-2">
                    {(["bold", "classic"] as const).map((s) => (
                      <button
                        key={s}
                        onClick={() => setCaptionStyle(s)}
                        className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors
                          ${captionStyle === s ? "opt opt-on" : "opt"}`}
                      >
                        {s === "bold" ? "Bold word-by-word" : "Classic"}
                      </button>
                    ))}
                  </div>
                </div>
                <div>
                  <p className="text-xs font-medium text-muted-foreground mb-1.5">Position</p>
                  <div className="flex gap-2">
                    {([
                      { key: "top" as const, icon: AlignStartVertical },
                      { key: "middle" as const, icon: AlignCenterVertical },
                      { key: "bottom" as const, icon: AlignEndVertical },
                    ]).map(({ key, icon: Icon }) => (
                      <button
                        key={key}
                        onClick={() => { setCaptionPosition(key); setCaptionY(null); }}
                        title={key}
                        className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium capitalize transition-colors
                          ${captionY === null && captionPosition === key ? "opt opt-on" : "opt"}`}
                      >
                        <Icon size={12} /> {key}
                      </button>
                    ))}
                  </div>
                </div>
                <div>
                  <p className="text-xs font-medium text-muted-foreground mb-1.5">Font</p>
                  <select
                    value={captionFont}
                    onChange={(e) => setCaptionFont(e.target.value)}
                    className="rounded-lg border border-border bg-background px-2 py-1.5 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                  >
                    {captionFonts.map((f) => (
                      <option key={f} value={f}>{f}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <div className="flex items-center justify-between mb-1.5 gap-3">
                    <p className="text-xs font-medium text-muted-foreground">Size</p>
                    <span className="text-xs text-primary">{captionFontSize}</span>
                  </div>
                  <input
                    type="range" min="28" max="140" step="2"
                    value={captionFontSize || 80}
                    onChange={(e) => setCaptionFontSize(Number(e.target.value))}
                    className="w-28 h-2 rounded-lg appearance-none cursor-pointer accent-primary"
                  />
                </div>
              </div>

              <div className="max-h-64 overflow-y-auto rounded-lg border border-border divide-y divide-border">
                {cues.map((cue, i) => (
                  <div key={i} className="flex items-center gap-3 px-3 py-2">
                    <span className="w-16 shrink-0 font-mono text-[10px] text-muted-foreground">{cue.start.slice(0, 8)}</span>
                    <input
                      className="flex-1 rounded-md border border-border bg-background px-2 py-1 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                      value={cue.text}
                      onChange={(e) => {
                        const next = [...cues];
                        next[i] = { ...cue, text: e.target.value };
                        setCues(next);
                        setCaptionsSaved(false);
                      }}
                    />
                  </div>
                ))}
              </div>

              <button
                onClick={saveCaptions}
                disabled={savingCaptions}
                className="mt-3 w-full flex items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all disabled:opacity-50"
              >
                {savingCaptions ? <><Loader2 size={14} className="animate-spin" /> Re-rendering captions…</> : "Save Caption Changes"}
              </button>
              {captionsSaved && (
                <p className="mt-2 flex items-center gap-1.5 text-xs font-medium text-primary"><CheckCircle2 size={12} /> Saved — the preview above now reflects it.</p>
              )}
              {captionsError && <p className="mt-2 text-xs text-red-400">{captionsError}</p>}
            </div>
          )}

          {exportError && (
            <div className="mt-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">{exportError}</div>
          )}
        </div>
      </div>
    </DashboardLayout>
  );
};

export default Export;
