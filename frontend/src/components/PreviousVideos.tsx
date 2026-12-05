import { useEffect, useState } from "react";
import { ChevronDown, ChevronUp, Clock, ExternalLink, Eye, Heart, History, MessageCircle } from "lucide-react";
import { PlatformBadge } from "@/components/PlatformBadge";
import { AccountName, ReuseButton } from "@/components/ReuseButton";
import { apiFetch } from "@/lib/apiClient";

export interface HistoryItem {
  publish_job_id: string;
  project_id: string;
  title: string;
  topic: string;
  platform: string;
  account_id?: string | null;
  account_name?: string | null;   // the channel or Page it went to
  status: string;          // "published" | "scheduled"
  external_url: string | null;
  when: string | null;     // publish time, or the scheduled time
  views: number | null;
  likes: number | null;
  comments: number | null;
}

const SHOW_FIRST = 5;

/** One script/video and every place it was posted: the same video sent to YouTube and Facebook is one entry, not two. */
export interface VideoEntry { project_id: string; title: string; topic: string; when: string | null; posts: HistoryItem[] }

export function groupByVideo(items: HistoryItem[]): VideoEntry[] {
  const out: VideoEntry[] = [];
  const byProject = new Map<string, VideoEntry>();
  for (const it of items) {                       // newest first, so each entry keeps its newest post's date
    let entry = byProject.get(it.project_id);
    if (!entry) {
      entry = { project_id: it.project_id, title: it.title, topic: it.topic, when: it.when, posts: [] };
      byProject.set(it.project_id, entry);
      out.push(entry);
    }
    entry.posts.push(it);
    if (it.when && (!entry.when || it.when > entry.when)) entry.when = it.when;    // the entry shows its newest post's date
  }
  for (const e of out) e.posts.sort((a, b) => (a.platform === b.platform ? 0 : a.platform === "youtube" ? -1 : 1));
  return out;
}

function Topic({ text }: { text: string }) {
  const [more, setMore] = useState(false);
  if (!text) return null;
  const long = text.length > 180;
  return (
    <p className="text-xs text-muted-foreground">
      <span className={more ? "" : "line-clamp-2"}>Topic: {text}</span>
      {long && (
        <button type="button" onClick={() => setMore((m) => !m)} className="text-[11px] font-medium text-primary hover:underline">
          {more ? "Show less" : "Show more"}
        </button>
      )}
    </p>
  );
}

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
  const entries = items ? groupByVideo(items) : [];
  const shown = all ? entries : entries.slice(0, SHOW_FIRST);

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
          {items && <span className="rounded-full bg-secondary px-2 py-0.5 text-[11px] text-muted-foreground">{entries.length}</span>}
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
              <li key={v.project_id} className="py-3">
                <div className="flex items-start gap-3">
                  <div className="min-w-0 flex-1">
                    <span className="flex items-center gap-1.5 text-[11px] text-muted-foreground tabular-nums"><Clock size={11} /> {formatWhen(v.when)}</span>
                    <p className="mt-0.5 text-sm font-medium text-foreground">{v.title}</p>
                    <Topic text={v.topic} />
                  </div>
                  <ReuseButton projectId={v.project_id} className="shrink-0 text-xs" />
                </div>
                <div className="mt-2 flex flex-col gap-1.5 border-l-2 border-border pl-3">
                  {v.posts.map((p) => (
                    <div key={p.publish_job_id} className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-muted-foreground">
                      <PlatformBadge platform={p.platform} />
                      <AccountName name={p.account_name} />
                      <span className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${p.status === "published" ? "bg-primary/10 text-primary" : "bg-secondary text-muted-foreground"}`}>
                        {p.status === "published" ? "Published" : "Scheduled"}
                      </span>
                      <span className="tabular-nums">{formatWhen(p.when)}</span>
                      {p.status === "published" && (
                        <>
                          <span className="flex items-center gap-1"><Eye size={11} /> {p.views ?? "—"}</span>
                          <span className="flex items-center gap-1"><Heart size={11} /> {p.likes ?? "—"}</span>
                          <span className="flex items-center gap-1"><MessageCircle size={11} /> {p.comments ?? "—"}</span>
                        </>
                      )}
                      {p.external_url && (
                        <a href={p.external_url} target="_blank" rel="noreferrer" className="flex items-center gap-1 text-primary hover:underline">
                          Open <ExternalLink size={11} />
                        </a>
                      )}
                    </div>
                  ))}
                </div>
              </li>
            ))}
          </ul>
          {entries.length > SHOW_FIRST && (
            <button type="button" onClick={() => setAll((a) => !a)} className="mt-2 text-xs font-medium text-primary hover:underline">
              {all ? "Show fewer" : `Show all ${entries.length}`}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
