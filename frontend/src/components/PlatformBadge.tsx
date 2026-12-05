import { Facebook, Youtube } from "lucide-react";

/** One look for each platform everywhere it is shown (Analytics, history), so a number is never ambiguous. Colour AND name AND icon. */
export const PLATFORMS = {
  youtube: { label: "YouTube Short", short: "YouTube", Icon: Youtube, chip: "border-red-500/30 bg-red-500/10 text-red-600 dark:text-red-400", edge: "border-t-red-500/60", text: "text-red-600 dark:text-red-400" },
  facebook: { label: "Facebook Reel", short: "Facebook", Icon: Facebook, chip: "border-blue-500/30 bg-blue-500/10 text-blue-600 dark:text-blue-400", edge: "border-t-blue-500/60", text: "text-blue-600 dark:text-blue-400" },
} as const;

export type PlatformKey = keyof typeof PLATFORMS;

export function platformOf(name: string | null | undefined): (typeof PLATFORMS)[PlatformKey] | null {
  return name === "youtube" || name === "facebook" ? PLATFORMS[name] : null;
}

const SOLID: Record<string, string> = { youtube: "#FF0000", facebook: "#1877F2" };

/** `solid`: white on the platform's own colour, for use on top of a picture or video where the soft chip cannot be read. */
export function PlatformBadge({ platform, long = true, solid = false }: { platform: string; long?: boolean; solid?: boolean }) {
  const p = platformOf(platform);
  if (!p) return <span className="rounded-full border border-border px-2 py-0.5 text-[11px] capitalize text-muted-foreground">{platform}</span>;
  const Icon = p.Icon;
  if (solid) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold text-white shadow-sm" style={{ background: SOLID[platform] }}>
        <Icon size={11} /> {long ? p.label : p.short}
      </span>
    );
  }
  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium ${p.chip}`}>
      <Icon size={11} /> {long ? p.label : p.short}
    </span>
  );
}
