import { Plus, Youtube, Facebook, Twitter } from "lucide-react";
import { cn } from "@/lib/utils";

type Status = "online" | "offline" | "warning";

const RedditIcon = ({ className }: { className?: string }) => (
  <svg viewBox="0 0 24 24" fill="currentColor" className={className} aria-hidden="true">
    <path d="M22 12.07c0-1.21-.99-2.2-2.2-2.2-.59 0-1.13.23-1.52.61-1.5-1.05-3.55-1.72-5.83-1.8l1.18-3.72 3.19.75c.04.97.83 1.74 1.81 1.74 1 0 1.81-.81 1.81-1.81S19.63 3.83 18.63 3.83c-.71 0-1.32.41-1.62 1l-3.55-.84a.4.4 0 0 0-.48.27l-1.32 4.16c-2.31.06-4.39.73-5.91 1.79a2.18 2.18 0 0 0-1.51-.61C3.02 9.6 2 10.59 2 11.8c0 .87.51 1.62 1.25 1.97-.03.21-.05.42-.05.64 0 3.27 3.95 5.93 8.81 5.93s8.81-2.65 8.81-5.93c0-.21-.02-.42-.05-.62.74-.35 1.24-1.1 1.24-1.97zM7 13.5c0-.83.67-1.5 1.5-1.5s1.5.67 1.5 1.5-.67 1.5-1.5 1.5S7 14.33 7 13.5zm8.71 3.74c-1.05 1.05-3.07 1.13-3.66 1.13s-2.61-.08-3.66-1.13a.4.4 0 0 1 .56-.56c.66.66 2.08.9 3.1.9s2.43-.24 3.1-.9a.4.4 0 0 1 .56.56zm-.21-2.24c-.83 0-1.5-.67-1.5-1.5s.67-1.5 1.5-1.5 1.5.67 1.5 1.5-.67 1.5-1.5 1.5z"/>
  </svg>
);

const PinterestIcon = ({ className }: { className?: string }) => (
  <svg viewBox="0 0 24 24" fill="currentColor" className={className} aria-hidden="true">
    <path d="M12 2C6.48 2 2 6.48 2 12c0 4.24 2.64 7.85 6.36 9.31-.09-.79-.17-2 .04-2.86.19-.78 1.21-4.95 1.21-4.95s-.31-.62-.31-1.53c0-1.43.83-2.5 1.86-2.5.88 0 1.3.66 1.3 1.45 0 .88-.56 2.2-.85 3.42-.24 1.02.51 1.86 1.52 1.86 1.83 0 3.23-1.93 3.23-4.71 0-2.46-1.77-4.18-4.3-4.18-2.93 0-4.65 2.2-4.65 4.47 0 .89.34 1.84.77 2.36.08.1.09.19.07.29-.08.32-.25 1.02-.28 1.16-.04.19-.15.23-.34.14-1.25-.58-2.03-2.4-2.03-3.87 0-3.15 2.29-6.04 6.6-6.04 3.46 0 6.16 2.47 6.16 5.77 0 3.45-2.17 6.22-5.19 6.22-1.01 0-1.97-.53-2.29-1.15l-.62 2.38c-.23.87-.83 1.96-1.24 2.62.93.29 1.93.44 2.96.44 5.52 0 10-4.48 10-10S17.52 2 12 2z"/>
  </svg>
);

const accounts: { name: string; handle: string; icon: React.ComponentType<{ className?: string }>; status: Status }[] = [
  { name: "YouTube", handle: "@clipify", icon: Youtube, status: "online" },
  { name: "Facebook", handle: "@clipify", icon: Facebook, status: "online" },
  { name: "X / Twitter", handle: "@clipify", icon: Twitter, status: "offline" },
  { name: "Reddit", handle: "u/clipify", icon: RedditIcon, status: "online" },
  { name: "Pinterest", handle: "@clipify", icon: PinterestIcon, status: "warning" },
];

const statusStyles: Record<Status, string> = {
  online: "bg-status-online shadow-[0_0_8px_hsl(var(--status-online))]",
  offline: "bg-status-offline",
  warning: "bg-status-warning",
};

const statusLabel: Record<Status, string> = {
  online: "Connected",
  offline: "Disconnected",
  warning: "Reauth needed",
};

export function LinkedAccounts() {
  return (
    <section>
      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-lg font-semibold">Linked Accounts</h2>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-4">
        {/* Connect new */}
        <button className="group flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-border bg-card/50 p-5 min-h-[112px] hover:border-primary hover:bg-card transition-colors">
          <div className="flex h-10 w-10 items-center justify-center rounded-full bg-primary/10 text-primary group-hover:bg-primary group-hover:text-primary-foreground transition-colors">
            <Plus className="h-5 w-5" />
          </div>
          <span className="text-sm font-medium">Connect New</span>
        </button>

        {accounts.map((acc) => (
          <div
            key={acc.name}
            className="flex items-center gap-3 rounded-xl border border-border bg-card p-4 hover:border-primary/40 transition-colors"
          >
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-secondary">
              <acc.icon className="h-5 w-5 text-foreground" />
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium truncate">{acc.name}</p>
              <p className="text-xs text-muted-foreground truncate">{acc.handle}</p>
            </div>
            <div className="flex flex-col items-end gap-1">
              <span className={cn("h-2 w-2 rounded-full", statusStyles[acc.status])} />
              <span className="text-[10px] text-muted-foreground">{statusLabel[acc.status]}</span>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
