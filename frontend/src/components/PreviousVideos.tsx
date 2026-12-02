import { useEffect, useState } from "react";
import { ChevronDown, ChevronUp, Clock, ExternalLink, Eye, Heart, History, MessageCircle, Youtube } from "lucide-react";
import { apiFetch } from "@/lib/apiClient";

export interface HistoryItem {
  publish_job_id: string;
  project_id: string;
  title: string;
  topic: string;
  platform: string;
  status: string;          // "published" | "scheduled"
  external_url: string | null;
  when: string | null;     // publish time, or the scheduled time
  views: number | null;
  likes: number | null;
  comments: number | null;
}

const SHOW_FIRST = 5;

export function formatWhen(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return `${d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}, ${d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}`;
}

/** Every video this person has already published or scheduled, with date, time and topic, so a new one is made knowing what went before. */
export function PreviousVideos({ className = "" }: { className?: string }) {
  const [items, setItems] = useState<HistoryItem[] | null>(null);
  const [error, setError] = useState(false);
  // Closed on a phone: the list is a reference, and open it pushed the topic box (the thing you came to type in) off the screen.
  const [open, setOpen] = useState(() => typeof window === "undefined" || window.matchMedia("(min-width: 768px)").matches);
  const [all, setAll] = useState(false);

  useEffect(() => {
    apiFetch<HistoryItem[]>("/publish/history?limit=100")
      .then(setItems)
      .catch(() => setError(true));
  }, []);

  if (error) return null;          // a history list is a convenience; never block the page on it
  const shown = items ? (all ? items : items.slice(0, SHOW_FIRST)) : [];

  return (
    <div className={`rounded-xl border border-border bg-card ${className}`}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-between gap-3 px-5 py-3.5 text-left"
        aria-expanded={open}
      >
        <span className="flex items-center gap-2.5">
          <span className="rounded-lg bg-primary/10 p-1.5 text-primary"><History size={14} /></span>
          <span className="text-sm font-semibold">Your previous videos</span>
          {items && <span className="rounded-full bg-secondary px-2 py-0.5 text-[11px] text-muted-foreground">{items.length}</span>}
        </span>
        {open ? <ChevronUp size={15} className="text-muted-foreground" /> : <ChevronDown size={15} className="text-muted-foreground" />}
      </button>

      {open && (
        <div className="border-t border-border px-5 py-3">
          {items === null && <p className="text-xs text-muted-foreground">Loading…</p>}
          {items && items.length === 0 && (
            <p className="text-xs text-muted-foreground">
              Nothing published yet. Once you publish or schedule a video it is listed here with its date, time and topic, so you always know what you have already posted.
            </p>
          )}
          <ul className="flex flex-col divide-y divide-border">
            {shown.map((v) => (
              <li key={v.publish_job_id} className="py-2.5">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <span className="flex items-center gap-1.5 text-xs text-muted-foreground tabular-nums">
                    <Clock size={11} /> {formatWhen(v.when)}
                  </span>
                  <span className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${v.status === "published" ? "bg-primary/10 text-primary" : "bg-secondary text-muted-foreground"}`}>
                    {v.status === "published" ? "Published" : "Scheduled"}
                  </span>
                  <span className="flex items-center gap-1 text-[11px] capitalize text-muted-foreground"><Youtube size={11} /> {v.platform}</span>
                </div>
                <p className="mt-1 text-sm font-medium text-foreground">{v.title}</p>
                <p className="text-xs text-muted-foreground">Topic: {v.topic}</p>
                <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-muted-foreground">
                  {v.status === "published" && (
                    <>
                      <span className="flex items-center gap-1"><Eye size={11} /> {v.views ?? "—"}</span>
                      <span className="flex items-center gap-1"><Heart size={11} /> {v.likes ?? "—"}</span>
                      <span className="flex items-center gap-1"><MessageCircle size={11} /> {v.comments ?? "—"}</span>
                    </>
                  )}
                  {v.external_url && (
                    <a href={v.external_url} target="_blank" rel="noreferrer" className="flex items-center gap-1 text-primary hover:underline">
                      Open <ExternalLink size={11} />
                    </a>
                  )}
                </div>
              </li>
            ))}
          </ul>
          {items && items.length > SHOW_FIRST && (
            <button type="button" onClick={() => setAll((a) => !a)} className="mt-2 text-xs font-medium text-primary hover:underline">
              {all ? "Show fewer" : `Show all ${items.length}`}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
