import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Loader2, Repeat2 } from "lucide-react";
import { openForReuse } from "@/lib/reuse";

/** Reopens an earlier video in Video Assembly to change scenes and publish it again (same account or another one). */
export function ReuseButton({ projectId, platform, className = "" }: { projectId: string; platform?: string; className?: string }) {
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const go = async () => {
    setBusy(true); setError("");
    try {
      await openForReuse(projectId, platform);
      navigate("/video");
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not open this video");
      setBusy(false);
    }
  };
  return (
    <span className="inline-flex flex-col items-start">
      <button type="button" onClick={go} disabled={busy} title="Open this video, change any scene, and publish it again to the same or another account"
        className={`inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline disabled:opacity-50 ${className}`}>
        {busy ? <Loader2 size={11} className="animate-spin" /> : <Repeat2 size={12} />} Edit & reuse
      </button>
      {error && <span className="max-w-[260px] text-[11px] text-red-400">{error}</span>}
    </span>
  );
}

/** The channel or Page a video went to, shown next to its platform badge. */
export function AccountName({ name }: { name: string | null | undefined }) {
  if (!name) return null;
  return <span className="max-w-[180px] truncate rounded-full bg-secondary px-2 py-0.5 text-[11px] font-medium text-foreground" title={`Published to ${name}`}>{name}</span>;
}
