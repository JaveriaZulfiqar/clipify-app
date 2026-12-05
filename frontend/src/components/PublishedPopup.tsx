import { useEffect, useState } from "react";
import { CalendarClock, ExternalLink, Facebook, Home, Youtube } from "lucide-react";
import { Celebration } from "@/components/Celebration";

/** One finished publish: where it went and how to open it. */
export interface PublishedPlace {
  platform: string;
  status: "published" | "scheduled";
  url: string | null;
  accountName: string | null;
  scheduledAt: string | null;
}

// Each platform's own look, so it is obvious at a glance where the video went.
const THEME = {
  youtube: {
    name: "YouTube", Icon: Youtube, brand: "#FF0000", brandText: "#ffffff", soft: "rgba(255,0,0,0.08)",
    live: "Your Short is live on YouTube", open: "Watch on YouTube",
    note: "YouTube can take a few minutes to finish processing a new upload.",
  },
  facebook: {
    name: "Facebook", Icon: Facebook, brand: "#1877F2", brandText: "#ffffff", soft: "rgba(24,119,242,0.09)",
    live: "Your Reel is live on Facebook", open: "View on Facebook",
    note: "Facebook shows the Reel on your Page and in the Reels feed.",
  },
} as const;

const HOME_AFTER_SECONDS = 10;

function PlaceCard({ place }: { place: PublishedPlace }) {
  const theme = THEME[place.platform as keyof typeof THEME] ?? THEME.youtube;
  const { Icon } = theme;
  const scheduled = place.status === "scheduled";
  return (
    <div className="w-full overflow-hidden rounded-2xl bg-card text-left shadow-2xl ring-1 ring-border sm:w-80">
      <div className="flex items-center gap-2.5 px-5 py-3.5" style={{ background: theme.brand, color: theme.brandText }}>
        <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-white/20"><Icon size={18} /></span>
        <span className="text-sm font-bold tracking-wide">{theme.name}</span>
        {place.accountName && <span className="ml-auto truncate text-xs font-medium opacity-90">{place.accountName}</span>}
      </div>
      <div className="px-5 py-4" style={{ background: theme.soft }}>
        <p className="text-lg font-bold leading-snug text-foreground">
          {scheduled ? `Scheduled on ${theme.name}` : theme.live}
        </p>
        <p className="mt-1 text-xs text-muted-foreground">
          {scheduled && place.scheduledAt
            ? <span className="inline-flex items-center gap-1"><CalendarClock size={12} /> Goes out {new Date(place.scheduledAt).toLocaleString()}</span>
            : theme.note}
        </p>
        {!scheduled && place.url && (
          <a href={place.url} target="_blank" rel="noreferrer"
            className="mt-3 inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-semibold transition hover:brightness-110"
            style={{ background: theme.brand, color: theme.brandText }}>
            <ExternalLink size={13} /> {theme.open}
          </a>
        )}
      </div>
    </div>
  );
}

/** Shown when a publish finishes: one card per platform in that platform's colours, then home after a short countdown. */
export function PublishedPopup({ places, failed = [], onStay, onHome }: {
  places: PublishedPlace[]; failed?: string[]; onStay: () => void; onHome: () => void;
}) {
  const [left, setLeft] = useState(HOME_AFTER_SECONDS);
  // When a platform failed, stay on the page so its error can be read; no automatic trip Home.
  const [counting, setCounting] = useState(failed.length === 0);
  const anyLive = places.some((p) => p.status === "published");

  useEffect(() => {
    if (!counting) return;
    if (left <= 0) { onHome(); return; }
    const t = setTimeout(() => setLeft((n) => n - 1), 1000);
    return () => clearTimeout(t);
  }, [left, counting, onHome]);

  return (
    <div className="fixed inset-0 z-[90] flex items-center justify-center bg-black/60 p-4 animate-in fade-in duration-200"
      role="dialog" aria-modal="true" aria-label={anyLive ? "Your video is published" : "Your video is scheduled"}>
      {anyLive && <Celebration show message={false} onDone={() => { /* the confetti ends on its own */ }} />}
      <div className="relative z-[101] flex max-h-full w-full max-w-5xl flex-col items-center gap-4 overflow-y-auto">
        <div className="flex w-full flex-col items-center justify-center gap-4 sm:flex-row sm:flex-wrap sm:items-stretch">
          {places.map((p, i) => <PlaceCard key={`${p.platform}-${i}`} place={p} />)}
        </div>
        <div className="flex flex-wrap items-center justify-center gap-2 rounded-xl bg-card/95 px-4 py-2.5 text-sm shadow-lg ring-1 ring-border">
          <span className={failed.length ? "text-red-500" : "text-muted-foreground"} aria-live="polite">
            {failed.length
              ? `${failed.map((f) => (f === "facebook" ? "Facebook" : "YouTube")).join(" and ")} did not publish. Press Stay here to see why.`
              : counting ? `Taking you to Home in ${left} s` : "You can go Home whenever you are ready."}
          </span>
          <button onClick={onHome} className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-primary-foreground hover:brightness-110">
            <Home size={13} /> Go to Home
          </button>
          <button onClick={() => { setCounting(false); onStay(); }} className="rounded-lg bg-secondary px-3 py-1.5 text-xs font-semibold hover:bg-secondary/80">
            Stay here
          </button>
        </div>
      </div>
    </div>
  );
}
