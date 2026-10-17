import { Youtube, Facebook } from "lucide-react";

// Shown only on a "both"-platform project — one toggle, synced through
// projectStore.activePlatform, that follows the user across Script/Voice/
// Video Assembly/Export/Publish instead of each page tracking its own
// platform choice independently.
export function PlatformToggle({ value, onChange }: {
  value: "youtube" | "facebook";
  onChange: (platform: "youtube" | "facebook") => void;
}) {
  return (
    <div className="flex shrink-0 items-center gap-0.5 rounded-lg border border-border bg-card p-0.5">
      {(["youtube", "facebook"] as const).map((p) => {
        const Icon = p === "youtube" ? Youtube : Facebook;
        const active = value === p;
        return (
          <button
            key={p}
            type="button"
            onClick={() => onChange(p)}
            className={`flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors
              ${active ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground"}`}
          >
            <Icon size={13} /> {p === "youtube" ? "YouTube" : "Facebook"}
          </button>
        );
      })}
    </div>
  );
}
