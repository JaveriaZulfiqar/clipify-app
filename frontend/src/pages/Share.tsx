import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { API_BASE_URL } from "@/lib/apiClient";

type View = { title: string; platform: string; script: string; hooks: string[]; has_video: boolean };

// Public, read-only page for a share link. No sign-in. The API only answers requests that say they want JSON (nginx routes on it), so the
// video is fetched as a blob with that header instead of being put in a <video src>.
const Share = () => {
  const { token } = useParams();
  const [view, setView] = useState<View | null>(null);
  const [error, setError] = useState("");
  const [videoUrl, setVideoUrl] = useState("");

  useEffect(() => {
    let revoke = "";
    (async () => {
      try {
        const r = await fetch(`${API_BASE_URL}/share/view/${token}`, { headers: { Accept: "application/json" } });
        if (!r.ok) throw new Error(r.status === 404 ? "This link is not valid any more." : "Could not open this link.");
        const v: View = await r.json();
        setView(v);
        if (v.has_video) {
          const vr = await fetch(`${API_BASE_URL}/share/view/${token}/video`, { headers: { Accept: "application/json, video/mp4" } });
          if (vr.ok) { revoke = URL.createObjectURL(await vr.blob()); setVideoUrl(revoke); }
        }
      } catch (e: unknown) {
        setError(e instanceof Error ? e.message : "Could not open this link.");
      }
    })();
    return () => { if (revoke) URL.revokeObjectURL(revoke); };
  }, [token]);

  if (error) return <div className="min-h-screen flex items-center justify-center bg-background text-muted-foreground p-6 text-center">{error}</div>;
  if (!view) return <div className="min-h-screen flex items-center justify-center bg-background"><Loader2 className="animate-spin text-primary" /></div>;
  return (
    <div className="min-h-screen bg-background text-foreground">
      <div className="mx-auto max-w-3xl px-5 py-8 flex flex-col gap-5">
        <div>
          <p className="text-xs text-muted-foreground">Shared with you · read only · made with Clipify</p>
          <h1 className="text-2xl font-semibold mt-1">{view.title}</h1>
        </div>
        {view.has_video && (videoUrl
          ? <video src={videoUrl} controls playsInline className="w-full max-w-sm rounded-xl border border-border mx-auto" />
          : <div className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 size={14} className="animate-spin" /> Loading the video…</div>)}
        {view.hooks.length > 0 && (
          <div className="rounded-xl border border-border bg-card p-4">
            <p className="text-sm font-medium mb-2">Opening hooks</p>
            <ul className="list-disc pl-5 text-sm space-y-1">{view.hooks.map((h, i) => <li key={i}>{h}</li>)}</ul>
          </div>
        )}
        {view.script && (
          <div className="rounded-xl border border-border bg-card p-4">
            <p className="text-sm font-medium mb-2">Script</p>
            <p className="text-sm whitespace-pre-wrap leading-relaxed">{view.script}</p>
          </div>
        )}
      </div>
    </div>
  );
};

export default Share;
