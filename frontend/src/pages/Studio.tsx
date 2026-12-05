import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Stage, Layer as KLayer, Image as KImage, Text as KText, Rect, Ellipse, Transformer } from "react-konva";
import Konva from "konva";
import {
  Wand2, Image as ImageIcon, Upload, Film, Type, Square, Circle, Undo2, Redo2, Download, Save, Eye, EyeOff, Lock, Unlock,
  Trash2, Copy, Eraser, Hand, ChevronUp, ChevronDown, Loader2, Layers, Sparkles, Scissors, ArrowLeft, Plus, CheckCircle2, AlertTriangle, XCircle, Smartphone, SlidersHorizontal, History,
} from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { MagicEditor, type MagicMode, type MagicResult } from "@/components/MagicEditor";
import { PageHeader } from "@/components/PageHeader";
import { ThumbPicture, type ThumbItem } from "@/components/ThumbnailGallery";
import { apiFetch, apiFetchBlob, apiFetchForm } from "@/lib/apiClient";
import { getCurrentProject } from "@/lib/projectStore";

type LayerType = "image" | "text" | "shape";
interface DLayer {
  id: string; type: LayerType; name: string;
  x: number; y: number; width: number; height: number; rotation: number; opacity: number; visible: boolean; locked: boolean;
  assetId?: string; flipX?: boolean;
  brightness?: number; contrast?: number; saturation?: number; blur?: number;   // picture adjustments (Konva filters)
  text?: string; fontFamily?: string; fontSize?: number; fill?: string; stroke?: string; strokeWidth?: number;
  align?: "left" | "center" | "right"; lineHeight?: number; shadow?: boolean;
  shape?: "rect" | "ellipse"; cornerRadius?: number; glow?: string | null;
}
interface Design { width: number; height: number; layers: DLayer[] }
interface CoachItem { id: string; status: "good" | "warn" | "fix"; title: string; tip: string }
interface CoachResult { score: number; label: string; items: CoachItem[]; relevance: number | null; note: string; text: { words: number } }

// One-click looks for a picture layer. Values are the same four sliders the person can fine-tune afterwards.
const LOOKS: { name: string; values: { brightness: number; contrast: number; saturation: number; blur: number } }[] = [
  { name: "Punchy", values: { brightness: 0.05, contrast: 20, saturation: 0.6, blur: 0 } },
  { name: "Cinematic", values: { brightness: -0.05, contrast: 15, saturation: -0.15, blur: 0 } },
  { name: "Bright & soft", values: { brightness: 0.12, contrast: -8, saturation: 0.1, blur: 0 } },
  { name: "Black & white", values: { brightness: 0, contrast: 12, saturation: -1, blur: 0 } },
];
const hasAdjustments = (l: DLayer) => !!(l.brightness || l.contrast || l.saturation || l.blur);
// Filters need the node cached; clearing the cache again when nothing is adjusted keeps untouched pictures sharp and cheap.
function syncFilters(n: Konva.Image, l: DLayer) {
  const adjusted = hasAdjustments(l);
  n.filters(adjusted ? [Konva.Filters.Brighten, Konva.Filters.Contrast, Konva.Filters.HSL, Konva.Filters.Blur] : []);
  n.brightness(l.brightness ?? 0); n.contrast(l.contrast ?? 0); n.saturation(l.saturation ?? 0); n.blurRadius(l.blur ?? 0);
  if (adjusted) n.cache(); else n.clearCache();
}

const ASPECTS: Record<string, [number, number]> = { "16:9": [1280, 720], "9:16": [720, 1280], "1:1": [1024, 1024], "4:3": [1024, 768] };
const FONTS = ["Anton", "Impact", "Arial Black", "Georgia", "Verdana", "Courier New"];
// What each starting layout looks like, in plain words. "Realistic scene" is the one that looks like real YouTube thumbnails.
const STYLE_CHOICES = [
  { key: "story", label: "Realistic scene (best)", hint: "One realistic photo of your topic: a person reacting to it in its real place, 2-4 big words" },
  { key: "reaction", label: "Face + headline", hint: "A big expressive face on one side, the headline on the other" },
  { key: "duo", label: "Versus (two sides)", hint: "Two people facing each other, title badge between: for X vs Y" },
  { key: "bignumber", label: "Big number", hint: "A huge number or short hook beside a person: for lists, money, stats" },
];
interface ImageResult { asset_id: string; width: number; height: number; source: string; checked?: boolean; fits?: boolean; main?: string }
/** What to tell the person about a generated picture: a stock stand-in, or a picture the checker could not match to the request. */
function imageNote(r: ImageResult): string {
  if (r.source === "stock") return "The free AI image quota is used up, so this is the closest real photo of it instead.";
  if (r.checked && r.fits === false) {
    return `The AI tried twice but the picture may not clearly show “${r.main}”. Check it before using it, or describe it more simply (what it is, then the setting), and try again.`;
  }
  return "";
}
const uid = () => Math.random().toString(36).slice(2, 12);
const card = "rounded-xl border border-border bg-card p-4";
const input = "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary";
const btn = "flex items-center gap-1.5 rounded-lg bg-secondary px-3 py-1.5 text-xs font-semibold text-foreground hover:bg-secondary/80 active:scale-95 transition-all disabled:opacity-40";
const btnMagic = "flex items-center gap-1.5 rounded-lg border-2 border-primary bg-primary/10 px-3 py-1.5 text-xs font-bold text-primary hover:bg-primary hover:text-primary-foreground active:scale-95 transition-all disabled:opacity-40";
const btnPrimary = "flex items-center gap-1.5 rounded-lg bg-primary px-3.5 py-2 text-xs font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all disabled:opacity-50";

// ---------------------------------------------------------------- pictures

const imageCache = new Map<string, HTMLImageElement>();

function useAssetImages(layers: DLayer[]) {
  const [, tick] = useState(0);
  useEffect(() => {
    let alive = true;
    for (const l of layers) {
      if (l.type !== "image" || !l.assetId || imageCache.has(l.assetId)) continue;
      const id = l.assetId;
      imageCache.set(id, new window.Image()); // placeholder so it is only fetched once
      apiFetchBlob(`/studio/asset/${id}`).then((blob) => {
        const img = new window.Image();
        img.onload = () => { imageCache.set(id, img); if (alive) tick((n) => n + 1); };
        img.src = URL.createObjectURL(blob);
      }).catch(() => imageCache.delete(id));
    }
    return () => { alive = false; };
  }, [layers]);
}

function AssetThumb({ id, className }: { id: string; className?: string }) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    let revoked = false;
    apiFetchBlob(`/studio/asset/${id}`).then((b) => { if (!revoked) setUrl(URL.createObjectURL(b)); }).catch(() => {});
    return () => { revoked = true; };
  }, [id]);
  return url ? <img src={url} alt="" className={className} /> : <div className={`${className} animate-pulse bg-secondary`} />;
}

// ---------------------------------------------------------------- page

const Studio = () => {
  const project = getCurrentProject();
  const [mode, setMode] = useState<"start" | "frames" | "edit">("start");
  const [design, setDesign] = useState<Design>({ width: 1280, height: 720, layers: [] });
  const [past, setPast] = useState<Design[]>([]);
  const [future, setFuture] = useState<Design[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [variants, setVariants] = useState<Design[]>([]);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [fontTick, setFontTick] = useState(0);

  // start-screen inputs
  const [topic, setTopic] = useState("");
  const [style, setStyle] = useState("story");
  const [imgPrompt, setImgPrompt] = useState("");
  const [aspect, setAspect] = useState("16:9");
  const [frames, setFrames] = useState<string[]>([]);
  const [saved, setSaved] = useState<{ projectId: string } | null>(null);
  const [attachToProject, setAttachToProject] = useState(!!project?.projectId);
  const [aiPrompt, setAiPrompt] = useState("");
  const [objPrompt, setObjPrompt] = useState("");
  const [coach, setCoach] = useState<CoachResult | null>(null);
  const [coachPreview, setCoachPreview] = useState("");
  const [coachOf, setCoachOf] = useState("");          // the design (as JSON) the coach last looked at
  const [magicFor, setMagicFor] = useState<string | null>(null);   // id of the picture layer open in the Magic Editor
  const [magicMode, setMagicMode] = useState<MagicMode>("edit");
  // A thumbnail reopened from the history belongs to its own project: saving puts the new version there.
  const [target, setTarget] = useState<{ projectId: string; title: string } | null>(null);
  const [history, setHistory] = useState<{ items: ThumbItem[]; total: number } | null>(null);
  const [historyChosen, setHistoryChosen] = useState(false);
  const [params, setParams] = useSearchParams();

  useEffect(() => { document.fonts?.load("40px Anton").then(() => setFontTick((n) => n + 1)).catch(() => {}); }, []);
  useAssetImages(design.layers);

  // ---- history
  const commit = useCallback((next: Design) => {
    setPast((p) => [...p.slice(-60), design]);
    setFuture([]);
    setDesign(next);
  }, [design]);
  const undo = () => setPast((p) => {
    if (!p.length) return p;
    setFuture((f) => [design, ...f]);
    setDesign(p[p.length - 1]);
    return p.slice(0, -1);
  });
  const redo = () => setFuture((f) => {
    if (!f.length) return f;
    setPast((p) => [...p, design]);
    setDesign(f[0]);
    return f.slice(1);
  });
  const patchLayer = (id: string, patch: Partial<DLayer>) =>
    commit({ ...design, layers: design.layers.map((l) => (l.id === id ? { ...l, ...patch } : l)) });
  const selected = design.layers.find((l) => l.id === selectedId) ?? null;

  const open = (d: Design, others: Design[] = [], into: { projectId: string; title: string } | null = null) => {
    setDesign(d); setPast([]); setFuture([]); setSelectedId(null); setVariants(others); setSaved(null); setMode("edit"); setError(""); setNote("");
    setTarget(into); setAttachToProject(!!(into || project?.projectId));
  };
  // Where "Use as my thumbnail" saves: the reopened thumbnail's project, else the project being worked on.
  const saveTo = target ?? (project?.projectId ? { projectId: project.projectId, title: project.topic ?? "" } : null);

  // ---- thumbnail history
  const loadHistory = useCallback((chosenOnly: boolean) => {
    apiFetch<{ thumbnails: ThumbItem[]; total: number }>(`/studio/thumbnails?limit=24&chosen_only=${chosenOnly}`)
      .then((r) => setHistory({ items: r.thumbnails, total: r.total }))
      .catch(() => setHistory({ items: [], total: 0 }));
  }, []);
  useEffect(() => { if (mode === "start") loadHistory(historyChosen); }, [mode, historyChosen, loadHistory]);

  const reopen = (projectId: string, artifactId: string) => run("Opening your thumbnail…", async () => {
    const res = await apiFetch<{ project_id: string; project_title: string; design: Design; layered: boolean }>("/studio/open-thumbnail", {
      method: "POST", body: JSON.stringify({ project_id: projectId, artifact_id: artifactId }),
    });
    open(res.design, [], { projectId: res.project_id, title: res.project_title });
    if (!res.layered) setNote("This thumbnail opens as one picture (it was made outside the Studio, or its layers are no longer stored). Add text, shapes or use the Magic eraser on top of it.");
  });
  // "Edit" in a project's thumbnail gallery links here with ?project=…&thumb=…
  useEffect(() => {
    const pid = params.get("project"), tid = params.get("thumb"), t = params.get("topic");
    if (t) { setTopic(t); setParams({}, { replace: true }); }
    if (!pid || !tid) return;
    setParams({}, { replace: true });
    reopen(pid, tid);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ---- starting points
  const run = async (label: string, fn: () => Promise<void>) => {
    setBusy(label); setError("");
    try { await fn(); } catch (e: unknown) { setError(e instanceof Error ? e.message : "Something went wrong"); } finally { setBusy(""); }
  };

  const fromTopic = () => run(style === "story" ? "Making a realistic picture of your topic and splitting it into layers… about 30 seconds" : "Finding photos and building layers… about 15 seconds", async () => {
    const res = await apiFetch<{ designs: Design[]; note?: string }>("/studio/thumbnail/layers", {
      method: "POST", body: JSON.stringify({ style, title: topic, script_text: project?.script ?? "" }),
    });
    open(res.designs[0], res.designs);
    if (res.note) setNote(res.note);
  });

  const splitAsset = async (assetId: string): Promise<Design> =>
    (await apiFetch<{ design: Design }>("/studio/split", { method: "POST", body: JSON.stringify({ asset_id: assetId }) })).design;

  const fromImageFile = (file: File, split: boolean) => run(split ? "Splitting into layers… about 10 seconds" : "Opening…", async () => {
    const form = new FormData(); form.append("file", file);
    const up = await apiFetchForm<{ asset_id: string; width: number; height: number }>("/studio/upload", form);
    if (split) { open(await splitAsset(up.asset_id)); return; }
    const k = Math.min(1, 1280 / Math.max(up.width, up.height));
    open({ width: Math.round(up.width * k), height: Math.round(up.height * k), layers: [{ ...baseLayer("image", "Picture"), assetId: up.asset_id, width: Math.round(up.width * k), height: Math.round(up.height * k) }] });
  });

  const fromVideoFile = (file: File) => run("Reading frames from your video…", async () => {
    const form = new FormData(); form.append("file", file);
    const res = await apiFetchForm<{ frames: string[] }>("/studio/frames", form);
    setFrames(res.frames); setMode("frames");
  });

  const generateStart = () => run("Creating your image…", async () => {
    const res = await apiFetch<ImageResult>("/studio/image", {
      method: "POST", body: JSON.stringify({ prompt: imgPrompt, aspect }),
    });
    const [w, h] = ASPECTS[aspect];
    open({ width: w, height: h, layers: [{ ...baseLayer("image", res.source === "ai" ? "AI image" : "Stock photo"), assetId: res.asset_id, width: w, height: h }] });
    setNote(imageNote(res));
  });

  const blank = () => {
    const [w, h] = ASPECTS[aspect];
    open({ width: w, height: h, layers: [{ ...baseLayer("shape", "Background"), shape: "rect", fill: "#1e293b", stroke: "#1e293b", strokeWidth: 0, width: w, height: h }] });
  };

  // ---- editing actions
  function baseLayer(type: LayerType, name: string): DLayer {
    return { id: uid(), type, name, x: 0, y: 0, width: 200, height: 200, rotation: 0, opacity: 1, visible: true, locked: false };
  }
  const addLayer = (l: DLayer) => { commit({ ...design, layers: [...design.layers, l] }); setSelectedId(l.id); };
  const addText = () => addLayer({ ...baseLayer("text", "Text"), x: design.width * 0.1, y: design.height * 0.1, width: design.width * 0.6, height: 120,
    text: "YOUR TEXT", fontFamily: "Anton", fontSize: Math.round(design.height * 0.16), fill: "#ffffff", stroke: "#000000", strokeWidth: 8, align: "left", lineHeight: 1, shadow: false });
  const addShape = (shape: "rect" | "ellipse") => addLayer({ ...baseLayer("shape", shape === "rect" ? "Rectangle" : "Ellipse"), x: design.width * 0.3, y: design.height * 0.3,
    width: design.width * 0.3, height: design.height * 0.25, shape, fill: "#ef4444", stroke: "#ffffff", strokeWidth: 0, cornerRadius: shape === "rect" ? 24 : 0 });
  const addUpload = (file: File) => run("Adding picture…", async () => {
    const form = new FormData(); form.append("file", file);
    const up = await apiFetchForm<{ asset_id: string; width: number; height: number }>("/studio/upload", form);
    const k = Math.min(1, (design.width * 0.6) / up.width, (design.height * 0.8) / up.height);
    addLayer({ ...baseLayer("image", file.name.replace(/\.[^.]+$/, "").slice(0, 24) || "Picture"), x: design.width * 0.2, y: design.height * 0.1, assetId: up.asset_id, width: up.width * k, height: up.height * k });
  });
  const addAi = () => run("Creating your image…", async () => {
    const res = await apiFetch<ImageResult>("/studio/image", {
      method: "POST", body: JSON.stringify({ prompt: aiPrompt, aspect: design.width >= design.height ? "16:9" : "9:16" }),
    });
    const k = Math.min(1, (design.width * 0.7) / res.width, (design.height * 0.9) / res.height);
    addLayer({ ...baseLayer("image", res.source === "ai" ? "AI image" : "Stock photo"), x: design.width * 0.15, y: design.height * 0.05, assetId: res.asset_id, width: res.width * k, height: res.height * k });
    setAiPrompt("");
    setNote(imageNote(res));
  });
  const addObject = () => run("Drawing the object and cutting it out… about 20 seconds", async () => {
    const res = await apiFetch<{ asset_id: string; width: number; height: number; source: string }>("/studio/magic/object", {
      method: "POST", body: JSON.stringify({ prompt: objPrompt }),
    });
    const k = Math.min((design.height * 0.45) / res.height, (design.width * 0.4) / res.width);
    const w = res.width * k, h = res.height * k;
    addLayer({ ...baseLayer("image", objPrompt.trim().slice(0, 24) || "Object"), x: (design.width - w) / 2, y: (design.height - h) / 2, assetId: res.asset_id, width: w, height: h });
    setObjPrompt("");
    setNote(res.source === "stock" ? "The free AI image quota is used up, so this object was cut out of the closest real photo instead." : "");
  });
  const cutoutObject = (l: DLayer) => run("Cutting out the main object… about 3 seconds", async () => {
    const res = await apiFetch<{ asset_id: string }>("/studio/magic/cutout-object", { method: "POST", body: JSON.stringify({ asset_id: l.assetId }) });
    patchLayer(l.id, { assetId: res.asset_id, name: `${l.name} (object)` });
  });
  const removeBackground = (l: DLayer) => run("Removing the background…", async () => {
    const res = await apiFetch<{ asset_id: string }>("/studio/cutout", { method: "POST", body: JSON.stringify({ asset_id: l.assetId }) });
    patchLayer(l.id, { assetId: res.asset_id, name: `${l.name} (cut out)` });
  });
  const splitLayer = (l: DLayer) => run("Splitting into layers… about 10 seconds", async () => {
    const d = await splitAsset(l.assetId!);
    const k = l.width / d.width;
    const parts: DLayer[] = d.layers.map((p) => ({ ...p, x: l.x + p.x * k, y: l.y + p.y * k, width: p.width * k, height: p.height * k, rotation: l.rotation }));
    const idx = design.layers.findIndex((x) => x.id === l.id);
    commit({ ...design, layers: [...design.layers.slice(0, idx), ...parts, ...design.layers.slice(idx + 1)] });
    setSelectedId(parts[parts.length - 1].id);
  });
  // What the Magic Editor hands back: either an edited picture for the same layer, or a cut-out placed exactly where it was on the canvas.
  const applyMagic = (l: DLayer, r: MagicResult) => {
    setMagicFor(null);
    if (r.kind === "replace") { patchLayer(l.id, { assetId: r.assetId }); return; }
    const kx = l.width / r.natural.w, ky = l.height / r.natural.h;
    const w = r.box.w * kx, h = r.box.h * ky;
    const localX = l.flipX ? l.width - (r.box.x + r.box.w) * kx : r.box.x * kx;   // a flipped layer shows its picture mirrored
    const localY = r.box.y * ky;
    const rad = (l.rotation * Math.PI) / 180;
    const piece: DLayer = {
      ...baseLayer("image", `${l.name} (cut out)`),
      x: l.x + localX * Math.cos(rad) - localY * Math.sin(rad), y: l.y + localX * Math.sin(rad) + localY * Math.cos(rad),
      width: w, height: h, rotation: l.rotation, flipX: l.flipX, assetId: r.layer.assetId,
      brightness: l.brightness, contrast: l.contrast, saturation: l.saturation, blur: l.blur, opacity: l.opacity,
    };
    const layers = design.layers.map((x) => (x.id === l.id ? { ...x, assetId: r.pictureAssetId } : x));
    layers.splice(layers.findIndex((x) => x.id === l.id) + 1, 0, piece);
    commit({ ...design, layers });
    setSelectedId(piece.id);
  };
  // The picture to erase in or move things out of: the selected picture, else the biggest visible one (usually the background).
  const magicTarget = (): DLayer | undefined => {
    if (selected?.type === "image" && selected.assetId && selected.visible) return selected;
    return [...design.layers].filter((l) => l.type === "image" && l.assetId && l.visible && !l.locked)
      .sort((a, b) => b.width * b.height - a.width * a.height)[0];
  };
  const openMagic = (m: MagicMode, layer?: DLayer) => {
    const target = layer ?? magicTarget();
    if (!target) { setError("Add a picture first: the magic tools work on pictures, not on text or shapes (those you can just click and delete)."); return; }
    setSelectedId(target.id); setMagicMode(m); setMagicFor(target.id);
  };
  const move = (id: string, dir: 1 | -1) => {
    const i = design.layers.findIndex((l) => l.id === id);
    const j = i + dir;
    if (i < 0 || j < 0 || j >= design.layers.length) return;
    const next = [...design.layers];
    [next[i], next[j]] = [next[j], next[i]];
    commit({ ...design, layers: next });
  };
  const duplicate = (l: DLayer) => addLayer({ ...l, id: uid(), name: `${l.name} copy`, x: l.x + 30, y: l.y + 30 });
  const remove = (id: string) => { commit({ ...design, layers: design.layers.filter((l) => l.id !== id) }); setSelectedId(null); };

  // keyboard: delete, undo/redo
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if ((e.key === "Delete" || e.key === "Backspace") && selected && !selected.locked) { e.preventDefault(); remove(selected.id); }
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z") { e.preventDefault(); if (e.shiftKey) redo(); else undo(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  // ---- stage
  const wrapRef = useRef<HTMLDivElement>(null);
  const stageRef = useRef<Konva.Stage>(null);
  const trRef = useRef<Konva.Transformer>(null);
  const nodes = useRef<Record<string, Konva.Node>>({});
  const [boxW, setBoxW] = useState(800);
  useEffect(() => {
    if (!wrapRef.current) return;
    const ro = new ResizeObserver(([e]) => setBoxW(e.contentRect.width));
    ro.observe(wrapRef.current);
    return () => ro.disconnect();
  }, [mode]);
  const scale = Math.min(boxW / design.width, 560 / design.height);

  useEffect(() => {
    const node = selectedId && !selected?.locked && selected?.visible ? nodes.current[selectedId] : null;
    trRef.current?.nodes(node ? [node] : []);
    trRef.current?.getLayer()?.batchDraw();
  }, [selectedId, design, selected?.locked, selected?.visible]);

  const commitNode = (l: DLayer, node: Konva.Node) => {
    const sx = node.scaleX(), sy = node.scaleY();
    node.scaleX(l.type === "image" && l.flipX ? -1 : 1); node.scaleY(1);
    if (l.type === "text") {
      patchLayer(l.id, { x: node.x(), y: node.y(), rotation: node.rotation(), width: Math.max(20, l.width * Math.abs(sx)), fontSize: Math.max(8, Math.round((l.fontSize ?? 40) * Math.abs(sy))) });
    } else if (l.type === "shape" && l.shape === "ellipse") {
      const w = Math.max(10, l.width * Math.abs(sx)), h = Math.max(10, l.height * Math.abs(sy));
      patchLayer(l.id, { x: node.x() - w / 2, y: node.y() - h / 2, width: w, height: h, rotation: node.rotation() });
    } else {
      patchLayer(l.id, { x: node.x(), y: node.y(), rotation: node.rotation(), width: Math.max(10, l.width * Math.abs(sx)), height: Math.max(10, l.height * Math.abs(sy)) });
    }
  };

  const renderLayer = (l: DLayer) => {
    if (!l.visible) return null;
    const common = {
      key: l.id, opacity: l.opacity, rotation: l.rotation, draggable: !l.locked,
      ref: (n: Konva.Node | null) => { if (n) nodes.current[l.id] = n; else delete nodes.current[l.id]; },
      onClick: () => setSelectedId(l.id), onTap: () => setSelectedId(l.id),
      onDblClick: () => { if (l.type === "image" && l.assetId && !l.locked) openMagic("move", l); },
      onDblTap: () => { if (l.type === "image" && l.assetId && !l.locked) openMagic("move", l); },
      onDragEnd: (e: Konva.KonvaEventObject<DragEvent>) => {
        const n = e.target;
        if (l.type === "shape" && l.shape === "ellipse") patchLayer(l.id, { x: n.x() - l.width / 2, y: n.y() - l.height / 2 });
        else patchLayer(l.id, { x: n.x(), y: n.y() });
      },
      onTransformEnd: (e: Konva.KonvaEventObject<Event>) => commitNode(l, e.target),
    };
    if (l.type === "image") {
      const img = l.assetId ? imageCache.get(l.assetId) : undefined;
      if (!img || !img.complete || !img.naturalWidth) return null;
      return <KImage {...common} image={img} x={l.x} y={l.y} width={l.width} height={l.height}
        ref={(n: Konva.Image | null) => { if (n) { nodes.current[l.id] = n; syncFilters(n, l); } else delete nodes.current[l.id]; }}
        scaleX={l.flipX ? -1 : 1} offsetX={l.flipX ? l.width : 0} />;
    }
    if (l.type === "text") {
      return <KText {...common} x={l.x} y={l.y} width={l.width} text={l.text ?? ""} fontFamily={l.fontFamily} fontSize={l.fontSize}
        fill={l.fill} stroke={l.strokeWidth ? l.stroke : undefined} strokeWidth={l.strokeWidth} fillAfterStrokeEnabled lineJoin="round"
        align={l.align} lineHeight={l.lineHeight} shadowColor="#000" shadowBlur={l.shadow ? 14 : 0} shadowOpacity={0.7} shadowOffset={{ x: 3, y: 4 }} />;
    }
    const glow = l.glow ? { shadowColor: l.glow, shadowBlur: 40, shadowOpacity: 0.9 } : {};
    if (l.shape === "ellipse") {
      return <Ellipse {...common} x={l.x + l.width / 2} y={l.y + l.height / 2} radiusX={l.width / 2} radiusY={l.height / 2}
        fill={l.fill} stroke={l.strokeWidth ? l.stroke : undefined} strokeWidth={l.strokeWidth} {...glow} />;
    }
    return <Rect {...common} x={l.x} y={l.y} width={l.width} height={l.height} cornerRadius={l.cornerRadius}
      fill={l.fill} stroke={l.strokeWidth ? l.stroke : undefined} strokeWidth={l.strokeWidth} {...glow} />;
  };

  // ---- export / save
  const renderPng = (): Promise<Blob> => new Promise((resolve, reject) => {
    const stage = stageRef.current;
    if (!stage) return reject(new Error("Nothing to export"));
    const had = trRef.current?.nodes() ?? [];
    trRef.current?.nodes([]);
    trRef.current?.getLayer()?.draw();
    stage.toBlob({ pixelRatio: 1 / scale, mimeType: "image/png", callback: (b) => {
      trRef.current?.nodes(had); trRef.current?.getLayer()?.draw();
      if (b) resolve(b); else reject(new Error("Could not render the image"));
    } } as never);
  });
  const download = () => run("Preparing download…", async () => {
    const blob = await renderPng();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = "clipify-thumbnail.png"; a.click();
  });
  const save = () => run("Saving…", async () => {
    const blob = await renderPng();
    const form = new FormData();
    form.append("png", blob, "thumbnail.png");
    form.append("design", JSON.stringify(design));
    form.append("title", topic || project?.topic || "Thumbnail");
    if (attachToProject && saveTo) form.append("project_id", saveTo.projectId);
    const res = await apiFetchForm<{ artifact_id: string; project_id: string }>("/studio/save", form);
    setSaved({ projectId: res.project_id });
  });

  const checkDesign = () => run("Checking your design…", async () => {
    const blob = await renderPng();
    const form = new FormData();
    form.append("png", blob, "thumbnail.png");
    form.append("design", JSON.stringify(design));
    form.append("topic", topic || project?.topic || "");
    const res = await apiFetchForm<CoachResult>("/studio/coach", form);
    setCoach(res);
    setCoachOf(JSON.stringify(design));
    setCoachPreview((old) => { if (old) URL.revokeObjectURL(old); return URL.createObjectURL(blob); });
  });
  const coachStale = !!coach && coachOf !== JSON.stringify(design);

  // ================================================================ render
  const historyCard = (
    <div className={`${card} lg:col-span-2`}>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <History size={16} className="text-primary" />
        <h2 className="text-sm font-semibold">Your thumbnails</h2>
        <span className="text-xs text-muted-foreground">{history ? `${history.total} made so far` : ""}</span>
        <div className="ml-auto flex gap-1.5">
          <button type="button" onClick={() => setHistoryChosen(false)} className={`rounded-full px-3 py-1 text-xs font-semibold ${!historyChosen ? "opt opt-on" : "opt"}`}>All</button>
          <button type="button" onClick={() => setHistoryChosen(true)} className={`rounded-full px-3 py-1 text-xs font-semibold ${historyChosen ? "opt opt-on" : "opt"}`}>Chosen for a video</button>
        </div>
      </div>
      {!history ? (
        <p className="flex items-center gap-2 text-xs text-muted-foreground"><Loader2 size={12} className="animate-spin" /> Loading…</p>
      ) : !history.items.length ? (
        <p className="text-xs text-muted-foreground">{historyChosen ? "No thumbnail has been chosen for a video yet." : "Nothing yet. Every thumbnail you make here or on the Export page will show up here."}</p>
      ) : (
        <>
          <p className="mb-2 text-xs text-muted-foreground">Click one to open it in the editor. Each project's full set is under Projects → Thumbnails.</p>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            {history.items.map((t) => (
              <button key={`${t.project_id}-${t.artifact_id}`} type="button" disabled={!!busy} onClick={() => reopen(t.project_id!, t.artifact_id)}
                title={`Open “${t.project_title}” thumbnail in the editor`}
                className={`overflow-hidden rounded-lg text-left transition-all disabled:opacity-50 ${t.chosen ? "border-[3px] border-primary" : "border-2 border-border hover:border-primary/60"}`}>
                <div className="relative">
                  <ThumbPicture projectId={t.project_id!} artifactId={t.artifact_id} className="aspect-video w-full" />
                  {t.chosen && <span className="absolute left-1 top-1 flex items-center gap-0.5 rounded bg-primary px-1 py-0.5 text-[9px] font-bold text-primary-foreground"><CheckCircle2 size={9} /> Chosen</span>}
                </div>
                <div className="px-2 py-1.5">
                  <p className="line-clamp-1 text-[11px] font-semibold">{t.project_title}</p>
                  <p className="line-clamp-1 text-[10px] text-muted-foreground">{t.label}</p>
                </div>
              </button>
            ))}
          </div>
          {history.total > history.items.length && (
            <p className="mt-2 text-[11px] text-muted-foreground">Showing the newest {history.items.length}. <Link to="/projects" className="font-semibold text-primary underline">See them by project</Link></p>
          )}
        </>
      )}
    </div>
  );

  const startScreen = (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      {historyCard}
      <div className={card}>
        <div className="mb-3 flex items-center gap-2"><Wand2 size={16} className="text-primary" /><h2 className="text-sm font-semibold">From a topic</h2></div>
        <p className="mb-3 text-xs text-muted-foreground">Type what the video is about and pick a starting layout. Every part (background, person, words, shapes) comes as its own layer you can move, resize, change or delete.</p>
        <input className={input} value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="e.g. 5 mind-blowing facts about the deep ocean" />
        <div className="mt-3 grid grid-cols-2 gap-2">
          {STYLE_CHOICES.map((s) => (
            <button key={s.key} onClick={() => setStyle(s.key)} aria-pressed={style === s.key} className={`relative rounded-lg px-3 py-2 text-left text-xs transition-all ${style === s.key ? "opt opt-on" : "opt-card"}`}>
              {style === s.key && <CheckCircle2 size={15} className="absolute right-2 top-2" />}
              <span className="pr-5 font-bold">{s.label}</span><br /><span className={style === s.key ? "opacity-90" : "text-muted-foreground"}>{s.hint}</span>
            </button>
          ))}
        </div>
        <button className={`${btnPrimary} mt-3`} disabled={!topic.trim() || !!busy} onClick={fromTopic}><Sparkles size={13} /> Build my thumbnail</button>
      </div>

      <div className={card}>
        <div className="mb-3 flex items-center gap-2"><Layers size={16} className="text-primary" /><h2 className="text-sm font-semibold">Upload an image — split it into layers</h2></div>
        <p className="mb-3 text-xs text-muted-foreground">Bring any picture. The person is cut out into their own layer and the background is filled in behind them, so you can move, resize or replace either one. Text already baked into the picture stays part of the background.</p>
        <div className="flex flex-wrap gap-2">
          <label className={`${btnPrimary} cursor-pointer`}><Scissors size={13} /> Choose an image & split
            <input type="file" accept="image/*" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) fromImageFile(f, true); }} />
          </label>
          <label className={`${btn} cursor-pointer`}><Upload size={13} /> Open as one layer
            <input type="file" accept="image/*" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) fromImageFile(f, false); }} />
          </label>
        </div>
      </div>

      <div className={card}>
        <div className="mb-3 flex items-center gap-2"><Film size={16} className="text-primary" /><h2 className="text-sm font-semibold">From your own video</h2></div>
        <p className="mb-3 text-xs text-muted-foreground">Upload a video you already have. We pull 8 frames; pick the best one and edit it as layers. The video itself isn't kept.</p>
        <label className={`${btnPrimary} w-fit cursor-pointer`}><Upload size={13} /> Choose a video
          <input type="file" accept="video/*" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) fromVideoFile(f); }} />
        </label>
      </div>

      <div className={card}>
        <div className="mb-3 flex items-center gap-2"><ImageIcon size={16} className="text-primary" /><h2 className="text-sm font-semibold">Generate an image</h2></div>
        <p className="mb-3 text-xs text-muted-foreground">Describe a picture and open it in the editor. Uses the free daily AI quota; if that's used up you get the closest real photo instead.</p>
        <textarea className={input} rows={2} value={imgPrompt} onChange={(e) => setImgPrompt(e.target.value)} placeholder="e.g. a glowing jellyfish in a dark blue ocean, cinematic" />
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <select className="rounded-lg border border-border bg-background px-2 py-1.5 text-xs" value={aspect} onChange={(e) => setAspect(e.target.value)}>
            {Object.keys(ASPECTS).map((a) => <option key={a}>{a}</option>)}
          </select>
          <button className={btnPrimary} disabled={!imgPrompt.trim() || !!busy} onClick={generateStart}><Sparkles size={13} /> Create image</button>
          <button className={btn} onClick={blank}><Plus size={13} /> Blank canvas instead</button>
        </div>
      </div>
    </div>
  );

  const framesScreen = (
    <div>
      <button className={`${btn} mb-3`} onClick={() => setMode("start")}><ArrowLeft size={13} /> Back</button>
      <p className="mb-3 text-sm text-foreground">Pick the frame to start from:</p>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {frames.map((id) => (
          <button key={id} disabled={!!busy} onClick={() => run("Splitting into layers… about 10 seconds", async () => open(await splitAsset(id)))}
            className="overflow-hidden rounded-lg border border-border hover:border-primary disabled:opacity-50">
            <AssetThumb id={id} className="aspect-video w-full object-cover" />
          </button>
        ))}
      </div>
    </div>
  );

  const editor = (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-[220px_1fr_260px]">
      {/* layers */}
      <div className={`${card} order-2 xl:order-1`}>
        <div className="mb-2 flex items-center gap-2"><Layers size={14} className="text-primary" /><h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Layers</h3></div>
        <div className="flex max-h-[520px] flex-col gap-1 overflow-y-auto">
          {[...design.layers].reverse().map((l) => (
            <div key={l.id} onClick={() => setSelectedId(l.id)}
              className={`flex cursor-pointer items-center gap-1 rounded-md border-2 px-1.5 py-1 text-xs ${selectedId === l.id ? "border-primary bg-primary/15 font-semibold" : "border-transparent hover:bg-secondary"}`}>
              <button title={l.visible ? "Hide" : "Show"} onClick={(e) => { e.stopPropagation(); patchLayer(l.id, { visible: !l.visible }); }} className="text-muted-foreground hover:text-foreground">{l.visible ? <Eye size={13} /> : <EyeOff size={13} />}</button>
              <button title={l.locked ? "Unlock" : "Lock"} onClick={(e) => { e.stopPropagation(); patchLayer(l.id, { locked: !l.locked }); }} className="text-muted-foreground hover:text-foreground">{l.locked ? <Lock size={12} /> : <Unlock size={12} />}</button>
              <span className="min-w-0 flex-1 truncate">{l.type === "text" ? `“${(l.text ?? "").split("\n")[0].slice(0, 14)}”` : l.name}</span>
              <button title="Move up" onClick={(e) => { e.stopPropagation(); move(l.id, 1); }} className="text-muted-foreground hover:text-foreground"><ChevronUp size={13} /></button>
              <button title="Move down" onClick={(e) => { e.stopPropagation(); move(l.id, -1); }} className="text-muted-foreground hover:text-foreground"><ChevronDown size={13} /></button>
            </div>
          ))}
        </div>
        <div className="mt-3 flex flex-wrap gap-1.5">
          <button className={btn} onClick={addText}><Type size={12} /> Text</button>
          <button className={btn} onClick={() => addShape("rect")}><Square size={12} /> Box</button>
          <button className={btn} onClick={() => addShape("ellipse")}><Circle size={12} /> Circle</button>
          <label className={`${btn} cursor-pointer`}><Upload size={12} /> Picture
            <input type="file" accept="image/*" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) addUpload(f); }} />
          </label>
        </div>
        <div className="mt-3">
          <p className="mb-1 text-[11px] font-medium text-muted-foreground">Add an AI picture as a layer</p>
          <div className="flex gap-1.5">
            <input className="min-w-0 flex-1 rounded-md border border-border bg-background px-2 py-1.5 text-xs" value={aiPrompt} onChange={(e) => setAiPrompt(e.target.value)} placeholder="describe it…" />
            <button className={btn} disabled={!aiPrompt.trim() || !!busy} onClick={addAi}><Sparkles size={12} /></button>
          </div>
        </div>
        <div className="mt-3">
          <p className="mb-1 text-[11px] font-medium text-muted-foreground">Add an object (no background)</p>
          <div className="flex gap-1.5">
            <input className="min-w-0 flex-1 rounded-md border border-border bg-background px-2 py-1.5 text-xs" value={objPrompt} onChange={(e) => setObjPrompt(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && objPrompt.trim() && !busy) addObject(); }} placeholder="e.g. a red electric guitar" />
            <button className={btn} disabled={!objPrompt.trim() || !!busy} onClick={addObject} title="Add the object as its own cut-out layer"><Wand2 size={12} /></button>
          </div>
          <p className="mt-1 text-[10px] leading-snug text-muted-foreground">Drawn by the AI image model, then cut out automatically. Works best for one clear thing (a guitar, a trophy, a phone).</p>
        </div>
      </div>

      {/* canvas */}
      <div className="order-1 min-w-0 xl:order-2">
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <button className={btn} onClick={() => { setMode("start"); setNote(""); setTarget(null); }}><ArrowLeft size={13} /> Start over</button>
          <button className={btn} onClick={undo} disabled={!past.length}><Undo2 size={13} /> Undo</button>
          <button className={btn} onClick={redo} disabled={!future.length}><Redo2 size={13} /> Redo</button>
          <button className={btnMagic} onClick={() => openMagic("erase")} disabled={!!busy} title="Brush over anything in the picture and it disappears"><Eraser size={13} /> Magic eraser</button>
          <button className={btnMagic} onClick={() => openMagic("move")} disabled={!!busy} title="Click a thing in the picture and pull it out so you can drag it"><Hand size={13} /> Move an object</button>
          <button className={btn} onClick={() => selected && !selected.locked && remove(selected.id)} disabled={!selected || selected.locked} title="Delete the selected layer (or press Delete)"><Trash2 size={13} /> Delete selected</button>
          {variants.length > 1 && variants.map((v, i) => (
            <button key={i} className={btn} onClick={() => { setDesign(v); setPast([]); setFuture([]); setSelectedId(null); }}>Version {i + 1}</button>
          ))}
          <span className="ml-auto" />
          <button className={btn} onClick={download} disabled={!!busy}><Download size={13} /> Download PNG</button>
          <button className={btnPrimary} onClick={save} disabled={!!busy}><Save size={13} /> Use as my thumbnail</button>
        </div>
        <p className="mb-2 text-[11px] text-muted-foreground">
          <span className="font-semibold text-foreground">Drag</span> anything to move it, pull the corners to resize, press <span className="font-semibold text-foreground">Delete</span> to remove it.
          To erase or move something that is part of a photo, use <span className="font-semibold text-foreground">Magic eraser</span> or <span className="font-semibold text-foreground">Move an object</span>, or double-click the photo.
        </p>
        <div ref={wrapRef} className="w-full overflow-hidden rounded-lg border border-border bg-[repeating-conic-gradient(#8881_0_25%,transparent_0_50%)] bg-[length:20px_20px]">
          <div style={{ width: design.width * scale, height: design.height * scale, margin: "0 auto" }} data-font-tick={fontTick}>
            <Stage ref={stageRef} width={design.width * scale} height={design.height * scale} scaleX={scale} scaleY={scale}
              onMouseDown={(e) => { if (e.target === e.target.getStage()) setSelectedId(null); }}>
              <KLayer>{design.layers.map(renderLayer)}</KLayer>
              <KLayer><Transformer ref={trRef} rotateEnabled keepRatio={selected?.type === "image"} boundBoxFunc={(o, n) => (n.width < 12 || n.height < 12 ? o : n)} /></KLayer>
            </Stage>
          </div>
        </div>
        {saved && (
          <div className="mt-3 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-600">
            Saved. It's the thumbnail for {attachToProject && saveTo ? `“${(saveTo.title || "your project").slice(0, 50)}” and will go out when you publish` : "a new project in your History"}.{" "}
            <Link to={`/projects/${saved.projectId}/versions`} className="font-semibold underline">Open in History</Link>{" · "}
            <Link to="/publish" className="font-semibold underline">Go to Publish</Link>
          </div>
        )}
        <div className={`${card} mt-4`}>
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <Smartphone size={15} className="text-primary" />
            <h3 className="text-sm font-semibold">Thumbnail coach</h3>
            <span className="text-[11px] text-muted-foreground">checks readability the way a phone feed shows it</span>
            <button className={`${btnPrimary} ml-auto`} onClick={checkDesign} disabled={!!busy}><Sparkles size={13} /> {coach ? "Check again" : "Check my design"}</button>
          </div>
          {!coach ? (
            <p className="text-xs text-muted-foreground">Press “Check my design” to see how readable it is at phone size, whether the words are big and few enough, and whether the picture matches your topic. You also get a preview of how it will look in a feed.</p>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-[1fr_200px]">
              <div>
                <div className="mb-2 flex items-baseline gap-2">
                  <span className="text-3xl font-bold tabular-nums">{Math.round(coach.score)}</span>
                  <span className="text-sm font-semibold">{coach.label}</span>
                  {coachStale && <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[11px] text-amber-600">You changed the design: check again</span>}
                </div>
                <ul className="flex flex-col gap-1.5">
                  {coach.items.map((i) => (
                    <li key={i.id} className="flex gap-2 text-xs">
                      {i.status === "good" ? <CheckCircle2 size={14} className="mt-0.5 shrink-0 text-emerald-500" />
                        : i.status === "warn" ? <AlertTriangle size={14} className="mt-0.5 shrink-0 text-amber-500" />
                        : <XCircle size={14} className="mt-0.5 shrink-0 text-red-500" />}
                      <span><span className="font-semibold">{i.title}.</span> <span className="text-muted-foreground">{i.tip}</span></span>
                    </li>
                  ))}
                </ul>
                <p className="mt-2 text-[11px] text-muted-foreground">{coach.note}</p>
              </div>
              <div>
                <p className="mb-1 text-[11px] font-medium text-muted-foreground">In a phone feed (real size)</p>
                <div className="w-[168px] rounded-md bg-background/60 p-1.5">
                  {coachPreview && <img src={coachPreview} alt="Thumbnail at phone-feed size" className="w-[168px] rounded-sm" style={{ aspectRatio: `${design.width} / ${design.height}` }} />}
                  <p className="mt-1.5 line-clamp-2 text-[11px] font-medium leading-snug">{(topic || project?.topic || "Your video title").slice(0, 70)}</p>
                  <p className="text-[10px] text-muted-foreground">Your channel · just now</p>
                </div>
              </div>
            </div>
          )}
        </div>
        {saveTo && (
          <label className="mt-3 flex cursor-pointer items-center gap-2 text-xs text-muted-foreground">
            <input type="checkbox" checked={attachToProject} onChange={(e) => setAttachToProject(e.target.checked)} />
            Save it as the thumbnail of {target ? "the project it came from" : "my current project"}{saveTo.title ? ` (“${saveTo.title.slice(0, 40)}”)` : ""}
          </label>
        )}
      </div>

      {/* properties */}
      <div className={`${card} order-3`}>
        <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">{selected ? selected.name : "Properties"}</h3>
        {!selected ? (
          <p className="text-xs text-muted-foreground">Click anything on the picture, or a layer in the list, to change it. Drag to move; drag the corners to resize; use the round handle to rotate. Press Delete to remove.</p>
        ) : (
          <div className="flex flex-col gap-3 text-xs">
            <label className="block"><span className="mb-1 block text-muted-foreground">Name</span>
              <input className={input} value={selected.name} onChange={(e) => patchLayer(selected.id, { name: e.target.value })} /></label>
            <label className="block"><span className="mb-1 block text-muted-foreground">Opacity {Math.round(selected.opacity * 100)}%</span>
              <input type="range" min={0} max={100} value={Math.round(selected.opacity * 100)} onChange={(e) => patchLayer(selected.id, { opacity: Number(e.target.value) / 100 })} className="w-full accent-primary" /></label>

            {selected.type === "text" && (<>
              <label className="block"><span className="mb-1 block text-muted-foreground">Text</span>
                <textarea className={input} rows={3} value={selected.text} onChange={(e) => patchLayer(selected.id, { text: e.target.value })} /></label>
              <label className="block"><span className="mb-1 block text-muted-foreground">Font</span>
                <select className={input} value={selected.fontFamily} onChange={(e) => patchLayer(selected.id, { fontFamily: e.target.value })}>{FONTS.map((f) => <option key={f}>{f}</option>)}</select></label>
              <label className="block"><span className="mb-1 block text-muted-foreground">Size {selected.fontSize}</span>
                <input type="range" min={16} max={400} value={selected.fontSize} onChange={(e) => patchLayer(selected.id, { fontSize: Number(e.target.value) })} className="w-full accent-primary" /></label>
              <div className="flex items-center gap-3">
                <label className="flex items-center gap-1.5"><span className="text-muted-foreground">Colour</span><input type="color" value={selected.fill} onChange={(e) => patchLayer(selected.id, { fill: e.target.value })} /></label>
                <label className="flex items-center gap-1.5"><span className="text-muted-foreground">Outline</span><input type="color" value={selected.stroke} onChange={(e) => patchLayer(selected.id, { stroke: e.target.value })} /></label>
              </div>
              <label className="block"><span className="mb-1 block text-muted-foreground">Outline width {selected.strokeWidth}</span>
                <input type="range" min={0} max={30} value={selected.strokeWidth} onChange={(e) => patchLayer(selected.id, { strokeWidth: Number(e.target.value) })} className="w-full accent-primary" /></label>
              <div className="flex gap-1.5">
                {(["left", "center", "right"] as const).map((a) => <button key={a} onClick={() => patchLayer(selected.id, { align: a })} className={`${btn} ${selected.align === a ? "!bg-primary !text-primary-foreground" : ""}`}>{a}</button>)}
              </div>
              <label className="flex items-center gap-2"><input type="checkbox" checked={!!selected.shadow} onChange={(e) => patchLayer(selected.id, { shadow: e.target.checked })} /> Drop shadow</label>
            </>)}

            {selected.type === "shape" && (<>
              <div className="flex items-center gap-3">
                <label className="flex items-center gap-1.5"><span className="text-muted-foreground">Fill</span><input type="color" value={selected.fill} onChange={(e) => patchLayer(selected.id, { fill: e.target.value })} /></label>
                <label className="flex items-center gap-1.5"><span className="text-muted-foreground">Edge</span><input type="color" value={selected.stroke} onChange={(e) => patchLayer(selected.id, { stroke: e.target.value })} /></label>
              </div>
              <label className="block"><span className="mb-1 block text-muted-foreground">Edge width {selected.strokeWidth}</span>
                <input type="range" min={0} max={30} value={selected.strokeWidth} onChange={(e) => patchLayer(selected.id, { strokeWidth: Number(e.target.value) })} className="w-full accent-primary" /></label>
              {selected.shape === "rect" && (
                <label className="block"><span className="mb-1 block text-muted-foreground">Rounded corners {Math.round(selected.cornerRadius ?? 0)}</span>
                  <input type="range" min={0} max={200} value={selected.cornerRadius ?? 0} onChange={(e) => patchLayer(selected.id, { cornerRadius: Number(e.target.value) })} className="w-full accent-primary" /></label>
              )}
              <label className="flex items-center gap-2"><input type="checkbox" checked={!!selected.glow} onChange={(e) => patchLayer(selected.id, { glow: e.target.checked ? "#3c8cff" : null })} /> Glow</label>
            </>)}

            {selected.type === "image" && (<>
              <div className="rounded-lg border border-border p-2">
                <div className="mb-2 flex items-center gap-1.5 font-semibold"><SlidersHorizontal size={12} className="text-primary" /> Adjust picture</div>
                <div className="mb-2 flex flex-wrap gap-1">
                  {LOOKS.map((lk) => <button key={lk.name} className={btn} onClick={() => patchLayer(selected.id, lk.values)}>{lk.name}</button>)}
                  <button className={btn} disabled={!hasAdjustments(selected)} onClick={() => patchLayer(selected.id, { brightness: 0, contrast: 0, saturation: 0, blur: 0 })}>Reset</button>
                </div>
                <label className="block"><span className="mb-1 block text-muted-foreground">Brightness {Math.round((selected.brightness ?? 0) * 100)}</span>
                  <input type="range" min={-50} max={50} value={Math.round((selected.brightness ?? 0) * 100)} onChange={(e) => patchLayer(selected.id, { brightness: Number(e.target.value) / 100 })} className="w-full accent-primary" /></label>
                <label className="block"><span className="mb-1 block text-muted-foreground">Contrast {Math.round(selected.contrast ?? 0)}</span>
                  <input type="range" min={-40} max={60} value={Math.round(selected.contrast ?? 0)} onChange={(e) => patchLayer(selected.id, { contrast: Number(e.target.value) })} className="w-full accent-primary" /></label>
                <label className="block"><span className="mb-1 block text-muted-foreground">Colour {Math.round((selected.saturation ?? 0) * 100)}</span>
                  <input type="range" min={-100} max={150} value={Math.round((selected.saturation ?? 0) * 100)} onChange={(e) => patchLayer(selected.id, { saturation: Number(e.target.value) / 100 })} className="w-full accent-primary" /></label>
                <label className="block"><span className="mb-1 block text-muted-foreground">Blur {Math.round(selected.blur ?? 0)}</span>
                  <input type="range" min={0} max={30} value={Math.round(selected.blur ?? 0)} onChange={(e) => patchLayer(selected.id, { blur: Number(e.target.value) })} className="w-full accent-primary" /></label>
              </div>
              <label className="flex items-center gap-2"><input type="checkbox" checked={!!selected.flipX} onChange={(e) => patchLayer(selected.id, { flipX: e.target.checked })} /> Flip left–right</label>
              <button className={btnPrimary} disabled={!!busy || !selected.assetId} onClick={() => openMagic("erase", selected)}><Eraser size={12} /> Magic eraser</button>
              <button className={btnPrimary} disabled={!!busy || !selected.assetId} onClick={() => openMagic("move", selected)}><Hand size={12} /> Move an object in it</button>
              <button className={btn} disabled={!!busy || !selected.assetId} onClick={() => openMagic("edit", selected)}><Wand2 size={12} /> All magic tools</button>
              <button className={btn} disabled={!!busy} onClick={() => removeBackground(selected)}><Scissors size={12} /> Remove background (person)</button>
              <button className={btn} disabled={!!busy} onClick={() => cutoutObject(selected)}><Scissors size={12} /> Remove background (object)</button>
              <button className={btn} disabled={!!busy} onClick={() => splitLayer(selected)}><Layers size={12} /> Split into layers</button>
            </>)}

            <div className="flex gap-1.5 border-t border-border pt-3">
              <button className={btn} onClick={() => duplicate(selected)}><Copy size={12} /> Duplicate</button>
              <button className={`${btn} text-red-400`} onClick={() => remove(selected.id)}><Trash2 size={12} /> Delete</button>
            </div>
          </div>
        )}
      </div>
    </div>
  );

  const magicLayer = magicFor ? design.layers.find((l) => l.id === magicFor && l.type === "image" && l.assetId) : undefined;
  const body = mode === "edit" ? editor : mode === "frames" ? framesScreen : startScreen;

  return (
    <DashboardLayout>
      <div className="flex h-full flex-col">
        <PageHeader
          icon={Wand2}
          title="Thumbnail & Image Studio"
          subtitle="Make or edit a thumbnail with full layer control — no video needed"
        />
        <div className="flex-1 overflow-y-auto px-6 py-5">
          {busy && (
            <div className="mb-4 flex items-center gap-2 rounded-lg border border-primary/30 bg-primary/5 px-3 py-2 text-xs text-foreground"><Loader2 size={13} className="animate-spin" /> {busy}</div>
          )}
          {error && <div className="mb-4 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-400">{error}</div>}
          {note && <div className="mb-4 rounded-lg border border-amber-500/30 bg-amber-500/5 p-3 text-xs text-amber-600">{note}</div>}
          {body}
        </div>
        {magicLayer && <MagicEditor key={`${magicLayer.id}-${magicMode}`} mode={magicMode} assetId={magicLayer.assetId!} onClose={() => setMagicFor(null)} onApply={(r) => applyMagic(magicLayer, r)} />}
      </div>
    </DashboardLayout>
  );
};

export default Studio;
