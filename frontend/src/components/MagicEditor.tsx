import { useCallback, useEffect, useRef, useState } from "react";
import { Brush, Eraser, Loader2, MousePointerClick, Scissors, Undo2, X, Copy, Trash2, Check } from "lucide-react";
import { apiFetch, apiFetchBlob } from "@/lib/apiClient";

/** What the Studio gets back when the person is done. */
export type MagicResult =
  | { kind: "replace"; assetId: string; width: number; height: number }
  | {
      kind: "lift";
      layer: { assetId: string; width: number; height: number };
      box: { x: number; y: number; w: number; h: number };           // where the cut-out sat, in picture pixels
      natural: { w: number; h: number };                              // size of the picture it came from
      pictureAssetId: string;                                         // the picture to keep under it (gap filled in, or untouched for a copy)
    };

/** "erase": brush over something and it disappears when you let go (like Canva's Magic Eraser). "move": click something and it is
 * pulled out to its own layer so it can be dragged anywhere (like Magic Grab). "edit": every tool, the person chooses. */
export type MagicMode = "erase" | "move" | "edit";
interface Props { assetId: string; onClose: () => void; onApply: (r: MagicResult) => void; mode?: MagicMode }
interface Point { x: number; y: number; label: 0 | 1 }
type Tool = "select" | "paint" | "unpaint";

const TINT = "rgba(255, 0, 90, 1)";
const btn = "flex items-center gap-1.5 rounded-lg bg-secondary px-3 py-1.5 text-xs font-semibold text-foreground hover:bg-secondary/80 active:scale-95 transition-all disabled:opacity-40";
const btnPrimary = "flex items-center gap-1.5 rounded-lg bg-primary px-3.5 py-2 text-xs font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all disabled:opacity-50";

export function MagicEditor({ assetId, onClose, onApply, mode = "edit" }: Props) {
  const [working, setWorking] = useState(assetId);          // the picture as edited so far
  const [history, setHistory] = useState<string[]>([]);      // earlier versions, for Undo
  const [imgUrl, setImgUrl] = useState("");
  const [natural, setNatural] = useState({ w: 0, h: 0 });
  const [tool, setTool] = useState<Tool>(mode === "erase" ? "paint" : "select");
  const [adds, setAdds] = useState(true);                    // select tool: a click adds to / removes from the selection
  const [brush, setBrush] = useState(40);                    // brush width as seen on screen
  const [points, setPoints] = useState<Point[]>([]);
  const [hasMask, setHasMask] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [cursor, setCursor] = useState<{ x: number; y: number } | null>(null);
  const [boxW, setBoxW] = useState(720);

  const maskRef = useRef<HTMLCanvasElement>(null);
  const wrapRef = useRef<HTMLDivElement>(null);
  const drawing = useRef<{ x: number; y: number } | null>(null);

  useEffect(() => {
    if (!wrapRef.current) return;
    const ro = new ResizeObserver(([e]) => setBoxW(e.contentRect.width));
    ro.observe(wrapRef.current);
    return () => ro.disconnect();
  }, []);

  // load the current picture
  useEffect(() => {
    let alive = true;
    let url = "";
    apiFetchBlob(`/studio/asset/${working}`).then((blob) => {
      url = URL.createObjectURL(blob);
      const img = new window.Image();
      img.onload = () => { if (alive) { setNatural({ w: img.naturalWidth, h: img.naturalHeight }); setImgUrl(url); } };
      img.src = url;
    }).catch(() => alive && setError("Could not open the picture."));
    return () => { alive = false; };
  }, [working]);

  const scale = natural.w ? Math.min(boxW / natural.w, 520 / natural.h, 1.6) : 1;
  const dispW = Math.round(natural.w * scale), dispH = Math.round(natural.h * scale);

  const clearMask = useCallback(() => {
    const c = maskRef.current;
    if (c) c.getContext("2d")?.clearRect(0, 0, c.width, c.height);
    setPoints([]); setHasMask(false);
  }, []);
  useEffect(() => { clearMask(); }, [natural.w, natural.h, clearMask]);

  const measureMask = (): boolean => {
    const c = maskRef.current; if (!c) return false;
    const t = document.createElement("canvas"); t.width = 48; t.height = 48;
    const g = t.getContext("2d")!; g.drawImage(c, 0, 0, 48, 48);
    const d = g.getImageData(0, 0, 48, 48).data;
    let any = false;
    for (let i = 3; i < d.length; i += 4) if (d[i] > 20) { any = true; break; }
    setHasMask(any);
    return any;
  };
  const maskPng = () => maskRef.current!.toDataURL("image/png");

  const run = async (label: string, fn: () => Promise<void>) => {
    setBusy(label); setError("");
    try { await fn(); } catch (e: unknown) { setError(e instanceof Error ? e.message : "Something went wrong"); } finally { setBusy(""); }
  };

  // ---- select by clicking
  const select = (next: Point[]) => run("Finding the edges…", async () => {
    const res = await apiFetch<{ mask: string; coverage: number }>("/studio/magic/select", {
      method: "POST", body: JSON.stringify({ asset_id: working, points: next }),
    });
    await new Promise<void>((resolve, reject) => {
      const img = new window.Image();
      img.onload = () => {
        const c = maskRef.current!; const g = c.getContext("2d")!;
        g.clearRect(0, 0, c.width, c.height);
        g.drawImage(img, 0, 0, c.width, c.height);
        g.globalCompositeOperation = "source-in"; g.fillStyle = TINT; g.fillRect(0, 0, c.width, c.height); g.globalCompositeOperation = "source-over";
        resolve();
      };
      img.onerror = () => reject(new Error("Could not read the selection"));
      img.src = res.mask;
    });
    setPoints(next);
    measureMask();
    if (res.coverage > 0.6) setError("That selected most of the picture. Click a smaller part, or use “Not part of it” on the background.");
  });

  const pos = (e: React.PointerEvent) => {
    const r = maskRef.current!.getBoundingClientRect();
    return { nx: (e.clientX - r.left) / r.width, ny: (e.clientY - r.top) / r.height };
  };

  const onPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (busy || !natural.w || !imgUrl) return;
    const { nx, ny } = pos(e);
    if (tool === "select") {
      const label: 0 | 1 = adds && !e.altKey ? 1 : 0;
      if (label === 0 && !points.some((p) => p.label === 1)) { setError("First click on the thing you want, then use “Not part of it” to trim."); return; }
      select([...points, { x: nx, y: ny, label }]);
      return;
    }
    e.currentTarget.setPointerCapture(e.pointerId);
    drawing.current = { x: nx * natural.w, y: ny * natural.h };
    stroke(drawing.current, drawing.current);
  };
  const onPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    setCursor({ x: e.clientX - r.left, y: e.clientY - r.top });
    if (!drawing.current) return;
    const { nx, ny } = pos(e);
    const p = { x: nx * natural.w, y: ny * natural.h };
    stroke(drawing.current, p);
    drawing.current = p;
  };
  const onPointerUp = () => {
    if (!drawing.current) return;
    drawing.current = null;
    // Magic eraser: what was brushed over goes as soon as the stroke ends.
    if (measureMask() && mode === "erase" && tool === "paint") erase();
  };
  const stroke = (a: { x: number; y: number }, b: { x: number; y: number }) => {
    const g = maskRef.current!.getContext("2d")!;
    g.lineCap = "round"; g.lineJoin = "round";
    g.lineWidth = brush / scale;
    g.strokeStyle = TINT;
    g.globalCompositeOperation = tool === "unpaint" ? "destination-out" : "source-over";
    g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(b.x + 0.01, b.y); g.stroke();
    g.globalCompositeOperation = "source-over";
  };

  // ---- actions
  const afterEdit = (id: string) => { setHistory((h) => [...h, working]); setWorking(id); clearMask(); };

  const erase = () => run("Filling in the gap… about 6 seconds", async () => {
    const res = await apiFetch<{ asset_id: string }>("/studio/magic/erase", { method: "POST", body: JSON.stringify({ asset_id: working, mask: maskPng() }) });
    afterEdit(res.asset_id);
  });

  const lift = (fill: boolean) => run(fill ? "Cutting it out and filling the gap… about 10 seconds" : "Cutting it out… about 3 seconds", async () => {
    const res = await apiFetch<{
      layer: { asset_id: string; width: number; height: number }; box: { x: number; y: number; w: number; h: number };
      natural: { w: number; h: number }; background: { asset_id: string } | null;
    }>("/studio/magic/lift", { method: "POST", body: JSON.stringify({ asset_id: working, mask: maskPng(), fill }) });
    onApply({
      kind: "lift", layer: { assetId: res.layer.asset_id, width: res.layer.width, height: res.layer.height },
      box: res.box, natural: res.natural, pictureAssetId: res.background?.asset_id ?? working,
    });
  });

  const undo = () => {
    const prev = history[history.length - 1];
    if (!prev) return;
    setHistory((h) => h.slice(0, -1)); setWorking(prev); clearMask();
  };
  const done = () => {
    if (working === assetId) { onClose(); return; }
    onApply({ kind: "replace", assetId: working, width: natural.w, height: natural.h });
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape" && !busy) onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [busy, onClose]);

  const toolBtn = (t: Tool, icon: React.ReactNode, label: string) => (
    <button aria-pressed={tool === t} className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-all ${tool === t ? "opt opt-on" : "opt"}`} onClick={() => setTool(t)}>{icon} {label}</button>
  );

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-3" role="dialog" aria-modal="true" aria-label="Magic Editor">
      <div className="flex max-h-full w-full max-w-6xl flex-col overflow-hidden rounded-xl border border-border bg-card shadow-2xl">
        <div className="flex items-center gap-2 border-b border-border px-4 py-2.5">
          <Scissors size={15} className="text-primary" />
          <h2 className="text-sm font-semibold">{mode === "erase" ? "Magic eraser" : mode === "move" ? "Move an object" : "Magic Editor"}</h2>
          <span className="text-[11px] text-muted-foreground">
            {mode === "erase" ? "brush over anything and let go: it disappears and the gap is filled in"
              : mode === "move" ? "click the thing you want to move, then pull it out and drag it on the canvas"
              : "remove or pull out anything in the picture"}
          </span>
          <button className="ml-auto text-muted-foreground hover:text-foreground" onClick={onClose} disabled={!!busy} aria-label="Close without applying"><X size={16} /></button>
        </div>

        <div className="grid min-h-0 flex-1 grid-cols-1 gap-4 overflow-y-auto p-4 lg:grid-cols-[1fr_280px]">
          <div ref={wrapRef} className="min-w-0">
            <div className="relative mx-auto select-none overflow-hidden rounded-lg border border-border bg-[repeating-conic-gradient(#8881_0_25%,transparent_0_50%)] bg-[length:20px_20px]"
              style={{ width: dispW || "100%", height: dispH || 240, touchAction: "none", cursor: tool === "select" ? "crosshair" : "none" }}
              onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={onPointerUp} onPointerLeave={() => { setCursor(null); onPointerUp(); }}>
              {imgUrl && <img src={imgUrl} alt="The picture being edited" className="pointer-events-none absolute inset-0 h-full w-full" draggable={false} />}
              <canvas ref={maskRef} width={natural.w || 1} height={natural.h || 1} className="pointer-events-none absolute inset-0 h-full w-full opacity-60" />
              {points.map((p, i) => (
                <span key={i} className={`pointer-events-none absolute h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white ${p.label ? "bg-emerald-500" : "bg-red-600"}`}
                  style={{ left: `${p.x * 100}%`, top: `${p.y * 100}%` }} />
              ))}
              {tool !== "select" && cursor && (
                <span className="pointer-events-none absolute rounded-full border-2 border-white/90 shadow"
                  style={{ width: brush, height: brush, left: cursor.x - brush / 2, top: cursor.y - brush / 2, background: tool === "paint" ? "rgba(255,0,90,.25)" : "rgba(255,255,255,.15)" }} />
              )}
              {!imgUrl && !error && (
                <div className="absolute inset-0 flex items-center justify-center">
                  <span className="flex items-center gap-2 text-xs text-muted-foreground"><Loader2 size={14} className="animate-spin" /> Opening the picture…</span>
                </div>
              )}
              {busy && (
                <div className="absolute inset-0 flex items-center justify-center bg-background/40">
                  <span className="flex items-center gap-2 rounded-lg bg-card px-3 py-2 text-xs shadow"><Loader2 size={14} className="animate-spin" /> {busy}</span>
                </div>
              )}
            </div>
            {error && <div className="mt-3 rounded-lg border border-red-500/30 bg-red-500/10 p-2.5 text-xs text-red-400">{error}</div>}
          </div>

          <div className="flex flex-col gap-3 text-xs">
            <div>
              {mode === "erase" && <p className="mb-2 rounded-lg border-2 border-primary/40 bg-primary/10 p-2 font-semibold text-foreground">Brush over what you want gone and let go. Repeat as often as you like, then press Done.</p>}
              {mode === "move" && <p className="mb-2 rounded-lg border-2 border-primary/40 bg-primary/10 p-2 font-semibold text-foreground">Click the thing to move. When it is highlighted, press “Pull it out so I can move it”, then drag it on the canvas.</p>}
              <p className="mb-1.5 font-semibold">1. Choose what to change</p>
              <div className="flex flex-wrap gap-1.5">
                {toolBtn("select", <MousePointerClick size={12} />, "Click it")}
                {toolBtn("paint", <Brush size={12} />, "Paint")}
                {toolBtn("unpaint", <Eraser size={12} />, "Unpaint")}
              </div>
              {tool === "select" ? (
                <div className="mt-2">
                  <div className="flex gap-1.5">
                    <button aria-pressed={adds} className={`flex items-center rounded-lg border-2 px-3 py-1.5 text-xs font-semibold ${adds ? "border-emerald-600 bg-emerald-600 text-white" : "border-emerald-600/40 bg-card"}`} onClick={() => setAdds(true)}>+ Part of it</button>
                    <button aria-pressed={!adds} className={`flex items-center rounded-lg border-2 px-3 py-1.5 text-xs font-semibold ${!adds ? "border-red-600 bg-red-600 text-white" : "border-red-600/40 bg-card"}`} onClick={() => setAdds(false)}>− Not part of it</button>
                  </div>
                  <p className="mt-1.5 text-muted-foreground">Click the thing. If it grabbed too little, click another part of it. If it grabbed too much, switch to “Not part of it” and click the extra bit.</p>
                </div>
              ) : (
                <label className="mt-2 block"><span className="mb-1 block text-muted-foreground">Brush size {brush}</span>
                  <input type="range" min={8} max={160} value={brush} onChange={(e) => setBrush(Number(e.target.value))} className="w-full accent-primary" /></label>
              )}
              <p className="mt-1.5 text-muted-foreground">You can click first, then paint to fix the edges. Paint a little beyond the thing, not just on it.</p>
              <button className={`${btn} mt-2`} disabled={!hasMask || !!busy} onClick={clearMask}>Clear selection</button>
            </div>

            <div>
              <p className="mb-1.5 font-semibold">2. Then</p>
              <div className="flex flex-col gap-1.5">
                {mode === "move" ? (<>
                  <button className={btnPrimary} disabled={!hasMask || !!busy} onClick={() => lift(true)}><Scissors size={13} /> Pull it out so I can move it</button>
                  <button className={btn} disabled={!hasMask || !!busy} onClick={erase}><Trash2 size={12} /> Remove it instead</button>
                </>) : (<>
                  <button className={btnPrimary} disabled={!hasMask || !!busy} onClick={erase}><Trash2 size={13} /> Remove it (fill the gap)</button>
                  <button className={btn} disabled={!hasMask || !!busy} onClick={() => lift(true)}><Scissors size={12} /> Pull it out to its own layer</button>
                </>)}
                <button className={btn} disabled={!hasMask || !!busy} onClick={() => lift(false)}><Copy size={12} /> Copy it to its own layer</button>
              </div>
              <p className="mt-1.5 text-muted-foreground">“Pull out” also fills the gap it leaves, so you can move or resize it on the canvas.</p>
            </div>

            <div className="flex items-center gap-1.5 border-t border-border pt-3">
              <button className={btn} disabled={!history.length || !!busy} onClick={undo}><Undo2 size={12} /> Undo</button>
              <button className={`${btnPrimary} ml-auto`} disabled={!!busy} onClick={done}><Check size={13} /> {working === assetId ? "Close" : "Done"}</button>
            </div>

            <p className="rounded-lg bg-secondary/60 p-2 text-[11px] leading-snug text-muted-foreground">
              Open AI models run on our server (LaMa fills gaps, MobileSAM finds edges). Gaps look best on skies, walls, floors, grass and blurred backgrounds, and worse on faces, hands, text and
              patterns. Very large gaps come out soft. It cannot paint new objects in; add those as a picture layer.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
