import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, ArrowRight, Check, Facebook, FolderOpen, History, Image as ImageIcon, Search, Youtube } from "lucide-react";
import { ThumbPicture } from "@/components/ThumbnailGallery";
import { ReuseButton } from "@/components/ReuseButton";
import { cn } from "@/lib/utils";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/EmptyState";

export interface PublishedPlace {
  platform: string;
  account_id: string | null;
  account_name: string | null;
  published_at: string | null;
}

export interface ProjectSummary {
  id: string;
  title: string;
  platform: string;
  updated_at: string;
  job_id: string | null;
  current_stage: string | null;
  status: string | null;
  has_script: boolean;
  has_voice: boolean;
  has_video: boolean;
  published_platforms: string[];
  published_to?: PublishedPlace[];
  /** The thumbnail that goes out with the video (or the newest one made), and how many were made. */
  thumbnail_id?: string | null;
  thumbnail_count?: number;
}

// Each platform's own colour, the same everywhere a channel or Page is shown.
const BRAND = {
  youtube: { name: "YouTube", kind: "YouTube channel", Icon: Youtube, color: "#FF0000" },
  facebook: { name: "Facebook", kind: "Facebook Page", Icon: Facebook, color: "#1877F2" },
} as const;
const brandOf = (p: string) => BRAND[p as keyof typeof BRAND] ?? BRAND.youtube;

const madeFor: Record<string, string> = { youtube: "YouTube Shorts", facebook: "Facebook Reels", both: "YouTube and Facebook" };

const SHOW_FIRST = 8;
const UNPUBLISHED = "unpublished";

/** Where a project's video went: one key per channel or Page. */
const placeKey = (p: PublishedPlace) => `${p.platform}:${p.account_id ?? p.account_name ?? "?"}`;

function places(p: ProjectSummary): PublishedPlace[] {
  if (p.published_to && p.published_to.length) return p.published_to;
  // Older servers only send the platforms: one unnamed place per platform.
  return p.published_platforms.map((platform) => ({ platform, account_id: null, account_name: null, published_at: null }));
}

function fmtDate(iso: string | null | undefined) {
  if (!iso) return "";
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

/** Script → Voice → Video → Published, as filled dots: what is done and what is next, at a glance. */
function Steps({ p }: { p: ProjectSummary }) {
  const steps = [
    { label: "Script", done: p.has_script },
    { label: "Voice", done: p.has_voice },
    { label: "Video", done: p.has_video },
    { label: "Published", done: p.published_platforms.length > 0 },
  ];
  return (
    <ol className="flex items-center gap-1" aria-label="Progress">
      {steps.map((s, i) => (
        <li key={s.label} className="flex items-center gap-1">
          <span className={cn("flex items-center gap-1 text-[10px] font-medium", s.done ? "text-foreground" : "text-muted-foreground/70")}>
            <span className={cn("flex h-3.5 w-3.5 items-center justify-center rounded-full",
              s.done ? "bg-primary text-primary-foreground" : "border border-border")}>
              {s.done && <Check size={9} strokeWidth={3} />}
            </span>
            {s.label}
          </span>
          {i < steps.length - 1 && <span className={cn("h-px w-2.5", s.done ? "bg-primary/60" : "bg-border")} />}
        </li>
      ))}
    </ol>
  );
}

function PlaceChip({ place }: { place: PublishedPlace }) {
  const b = brandOf(place.platform);
  return (
    <span className="inline-flex max-w-full items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold text-white" style={{ background: b.color }}>
      <b.Icon size={10} /> <span className="truncate">{place.account_name ?? b.name}</span>
    </span>
  );
}

function ProjectCard({ p, here }: { p: ProjectSummary; here?: string }) {
  const failed = p.status === "failed";
  const elsewhere = places(p).filter((pl) => placeKey(pl) !== here);
  const published = p.published_platforms.length > 0;
  return (
    <div className="group flex flex-col gap-2.5 rounded-xl border border-border bg-card p-4 transition-colors hover:border-primary/40">
      {p.thumbnail_id && (
        <Link to={`/projects/${p.id}/versions#thumbnails`} title="See every thumbnail made for this project" className="relative -mx-4 -mt-4 block overflow-hidden rounded-t-xl">
          <ThumbPicture projectId={p.id} artifactId={p.thumbnail_id} className="aspect-video w-full" />
          {(p.thumbnail_count ?? 0) > 0 && (
            <span className="absolute bottom-1.5 right-1.5 inline-flex items-center gap-1 rounded-md bg-black/70 px-1.5 py-0.5 text-[10px] font-semibold text-white">
              <ImageIcon size={10} /> {p.thumbnail_count} thumbnail{p.thumbnail_count === 1 ? "" : "s"}
            </span>
          )}
        </Link>
      )}
      <div className="min-w-0">
        <h3 className="line-clamp-2 text-sm font-semibold leading-snug" title={p.title}>{p.title}</h3>
        <p className="mt-1 text-[11px] text-muted-foreground">{madeFor[p.platform] ?? p.platform} · {fmtDate(p.updated_at)}</p>
      </div>
      <Steps p={p} />
      {failed && (
        <p className="flex items-center gap-1 text-[11px] text-red-500"><AlertTriangle size={11} /> The last render failed. Open it to try again.</p>
      )}
      {elsewhere.length > 0 && (
        <div className="flex flex-wrap items-center gap-1">
          <span className="text-[10px] text-muted-foreground">{here ? "Also on" : "Live on"}</span>
          {elsewhere.map((pl) => <PlaceChip key={placeKey(pl)} place={pl} />)}
        </div>
      )}
      <div className="mt-auto flex items-center gap-3 border-t border-border pt-2.5">
        {published && p.has_video ? (
          <ReuseButton projectId={p.id} className="text-xs" />
        ) : (
          <Link to={`/pipeline/${p.id}`} className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline">
            {p.has_video ? "Finish and publish" : "Continue"} <ArrowRight size={12} />
          </Link>
        )}
        <span className="ml-auto flex items-center gap-3">
          {published && (
            <Link to={`/pipeline/${p.id}`} className="text-xs font-medium text-muted-foreground hover:text-foreground">Open</Link>
          )}
          <Link to={`/projects/${p.id}/versions`} title="Every version of the script, voice, video and thumbnail"
            className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground hover:text-foreground">
            <History size={12} /> Versions
          </Link>
          {(p.thumbnail_count ?? 0) > 0 && (
            <Link to={`/projects/${p.id}/versions#thumbnails`} title="Every thumbnail made for this project"
              className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground hover:text-foreground">
              <ImageIcon size={12} /> Thumbnails
            </Link>
          )}
        </span>
      </div>
    </div>
  );
}

interface Section {
  key: string;
  title: string;
  subtitle: string;
  color?: string;
  Icon?: typeof Youtube;
  groups: { label?: string; items: ProjectSummary[] }[];
  count: number;
}

function SectionBlock({ s }: { s: Section }) {
  const [all, setAll] = useState(false);
  let budget = all ? Infinity : SHOW_FIRST;
  return (
    <section className="flex flex-col gap-3">
      <div className="flex items-center gap-3 border-b border-border pb-2">
        {s.Icon ? (
          <span className="flex h-8 w-8 items-center justify-center rounded-lg text-white" style={{ background: s.color }}><s.Icon size={16} /></span>
        ) : (
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-secondary text-muted-foreground"><FolderOpen size={16} /></span>
        )}
        <div className="min-w-0">
          <h2 className="truncate text-base font-semibold">{s.title}</h2>
          <p className="text-xs text-muted-foreground">{s.subtitle}</p>
        </div>
        <span className="ml-auto rounded-full bg-secondary px-2.5 py-0.5 text-xs font-medium text-muted-foreground tabular-nums">{s.count}</span>
      </div>
      {s.groups.map((g) => {
        if (budget <= 0 || g.items.length === 0) return null;
        const items = g.items.slice(0, budget);
        budget -= items.length;
        return (
          <div key={g.label ?? "all"} className="flex flex-col gap-2">
            {g.label && <p className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">{g.label} · {g.items.length}</p>}
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4">
              {items.map((p) => <ProjectCard key={p.id} p={p} here={s.key === UNPUBLISHED ? undefined : s.key} />)}
            </div>
          </div>
        );
      })}
      {s.count > SHOW_FIRST && (
        <button onClick={() => setAll((a) => !a)} className="self-start text-xs font-medium text-primary hover:underline">
          {all ? "Show fewer" : `Show all ${s.count}`}
        </button>
      )}
    </section>
  );
}

interface RecentProjectsProps {
  projects: ProjectSummary[];
  loading?: boolean;
}

/** Projects grouped by where they went: one section per YouTube channel and Facebook Page, then the ones not published yet
 *  (ready to publish first, then the ones still being made). A video posted to two places appears in both, marked "Also on". */
export function RecentProjects({ projects, loading }: RecentProjectsProps) {
  const [query, setQuery] = useState("");
  const [only, setOnly] = useState<string>("all");

  const q = query.trim().toLowerCase();
  const list = useMemo(() => (q ? projects.filter((p) => p.title.toLowerCase().includes(q)) : projects), [projects, q]);

  const sections = useMemo<Section[]>(() => {
    const byPlace = new Map<string, { place: PublishedPlace; items: ProjectSummary[] }>();
    const unpublished: ProjectSummary[] = [];
    for (const p of list) {
      const ps = places(p);
      if (ps.length === 0) unpublished.push(p);
      for (const pl of ps) {
        const k = placeKey(pl);
        if (!byPlace.has(k)) byPlace.set(k, { place: pl, items: [] });
        byPlace.get(k)!.items.push(p);
      }
    }
    const out: Section[] = [...byPlace.entries()]
      .sort((a, b) => (a[1].place.platform === b[1].place.platform ? b[1].items.length - a[1].items.length : a[1].place.platform === "youtube" ? -1 : 1))
      .map(([k, { place, items }]) => {
        const b = brandOf(place.platform);
        return {
          key: k, title: place.account_name ?? b.name, subtitle: `${b.kind} · ${items.length} video${items.length === 1 ? "" : "s"} published`,
          color: b.color, Icon: b.Icon, groups: [{ items }], count: items.length,
        };
      });
    if (unpublished.length) {
      const ready = unpublished.filter((p) => p.has_video);
      const making = unpublished.filter((p) => !p.has_video);
      out.push({
        key: UNPUBLISHED, title: "Not published yet", subtitle: "Finished videos waiting to be posted, and projects still being made",
        groups: [{ label: "Ready to publish", items: ready }, { label: "In progress", items: making }], count: unpublished.length,
      });
    }
    return out;
  }, [list]);

  // A chosen section that the search has emptied falls back to All, so matches elsewhere still show.
  const active = sections.some((s) => s.key === only) ? only : "all";
  const shown = active === "all" ? sections : sections.filter((s) => s.key === active);

  if (loading) {
    return (
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4">
        {[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-36 w-full rounded-xl" />)}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
        <label className="relative w-full lg:max-w-xs">
          <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
          <span className="sr-only">Search projects</span>
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search by title"
            className="w-full rounded-lg border border-border bg-card py-2 pl-9 pr-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary" />
        </label>
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Show projects from">
          <button onClick={() => setOnly("all")}
            className={cn("rounded-full border px-3 py-1 text-xs font-medium", active === "all" ? "border-primary bg-primary text-primary-foreground" : "border-border text-muted-foreground hover:text-foreground")}>
            All · {list.length}
          </button>
          {sections.map((s) => (
            <button key={s.key} onClick={() => setOnly(active === s.key ? "all" : s.key)} aria-pressed={active === s.key}
              className={cn("inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium",
                active === s.key ? "border-transparent text-white" : "border-border text-muted-foreground hover:text-foreground")}
              style={active === s.key ? { background: s.color ?? "hsl(var(--primary))" } : undefined}>
              {s.Icon ? <s.Icon size={12} style={active === s.key ? undefined : { color: s.color }} /> : null}
              {s.title} · {s.count}
            </button>
          ))}
        </div>
      </div>

      {shown.map((s) => <SectionBlock key={s.key} s={s} />)}
      {shown.length === 0 && (
        <EmptyState icon={FolderOpen} title={query ? `No project matches "${query}"` : "No projects yet"}
          description={query ? "Try another word from the title." : "Start one with New Project."} />
      )}
    </div>
  );
}
