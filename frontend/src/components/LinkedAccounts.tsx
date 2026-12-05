import { useState } from "react";
import { Plus, Youtube, Facebook, X, Loader2, Link2, RefreshCw, AlertTriangle } from "lucide-react";
import { cn } from "@/lib/utils";
import { apiFetch } from "@/lib/apiClient";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/EmptyState";

export interface LinkedAccount {
  id: string;
  platform: string;
  external_page_id: string;
  display_name: string | null;
  scopes: string | null;
  needs_reauth: boolean;
  persona?: string;
  videos?: number;
  last_published_at?: string | null;
}

const HOW_TO_ADD: Record<"youtube" | "facebook", string> = {
  youtube: "Google shows its account chooser: pick the other Google account, or the other channel if one Google account has several (Brand Accounts).",
  facebook: "Facebook remembers your last choice: on its screen press “Edit settings” (or “Edit previous settings”) and tick the extra Page as well. Pages already connected stay connected.",
};

const platformMeta: Record<string, { name: string; icon: typeof Youtube }> = {
  youtube: { name: "YouTube", icon: Youtube },
  facebook: { name: "Facebook", icon: Facebook },
};

interface ConnectResponse {
  redirect_url: string;
}

interface LinkedAccountsProps {
  accounts: LinkedAccount[];
  loading?: boolean;
  onDisconnected: (id: string) => void;
}

export function LinkedAccounts({ accounts, loading, onDisconnected }: LinkedAccountsProps) {
  const [connecting, setConnecting] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [disconnecting, setDisconnecting] = useState<string | null>(null);

  const connect = async (platform: "youtube" | "facebook") => {
    setError("");
    setConnecting(platform);
    try {
      const { redirect_url } = await apiFetch<ConnectResponse>(`/accounts/${platform}/connect`, { method: "POST" });
      window.location.href = redirect_url;
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : `Could not start ${platform} connection`);
      setConnecting(null);
    }
  };

  const disconnect = async (id: string) => {
    setDisconnecting(id);
    try {
      await apiFetch(`/accounts/${id}`, { method: "DELETE" });
      onDisconnected(id);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not disconnect account");
    } finally {
      setDisconnecting(null);
    }
  };

  return (
    <section>
      {error && (
        <div className="mb-4 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-400">{error}</div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {[0, 1].map((i) => <Skeleton key={i} className="h-20 w-full rounded-xl" />)}
        </div>
      ) : (
        <div className="flex flex-col gap-6">
          {accounts.length === 0 && (
            <EmptyState icon={Link2} title="No accounts connected yet" description="Connect a YouTube channel or a Facebook Page below to publish. You can connect several of each." />
          )}
          {(["youtube", "facebook"] as const).map((platform) => {
            const Icon = platformMeta[platform].icon;
            const mine = accounts.filter((a) => a.platform === platform);
            const noun = platform === "youtube" ? "channel" : "Page";
            return (
              <div key={platform}>
                <div className="mb-2 flex items-center gap-2">
                  <Icon className="h-4 w-4" />
                  <h3 className="text-sm font-semibold">{platform === "youtube" ? "YouTube channels" : "Facebook Pages"}</h3>
                  <span className="rounded-full bg-secondary px-2 py-0.5 text-[11px] text-muted-foreground">{mine.length}</span>
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
                  {mine.map((acc) => (
                    <div key={acc.id} className="flex items-center gap-3 rounded-xl border border-border bg-card p-4 transition-colors hover:border-primary/40">
                      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-secondary">
                        <Icon className="h-5 w-5 text-foreground" />
                      </div>
                      <div className="min-w-0 flex-1">
                        <p className="flex items-center gap-1.5 text-sm font-medium" title={acc.display_name ?? undefined}>
                          <span className={cn("h-2 w-2 shrink-0 rounded-full", acc.needs_reauth
                            ? "bg-amber-400 shadow-[0_0_8px_rgba(251,191,36,0.6)]"
                            : "bg-status-online shadow-[0_0_8px_hsl(var(--status-online))]")} />
                          <span className="truncate">{acc.display_name ?? platformMeta[platform].name}</span>
                        </p>
                        {acc.needs_reauth ? (
                          <p className="flex items-center gap-1 truncate text-xs text-amber-400"><AlertTriangle size={10} /> Reconnect needed</p>
                        ) : (
                          <p className="truncate text-xs text-muted-foreground">
                            {acc.videos ? `${acc.videos} video${acc.videos === 1 ? "" : "s"} published` : "No videos yet"}
                            {acc.last_published_at ? ` · last ${new Date(acc.last_published_at).toLocaleDateString()}` : ""}
                          </p>
                        )}
                        <div className="mt-1 flex items-center gap-3">
                          {acc.needs_reauth && (
                            <button onClick={() => connect(platform)} disabled={connecting === platform}
                              className="flex items-center gap-0.5 text-[11px] text-amber-400 transition-colors hover:text-amber-300">
                              {connecting === platform ? <Loader2 size={10} className="animate-spin" /> : <RefreshCw size={10} />} Reconnect
                            </button>
                          )}
                          <button onClick={() => disconnect(acc.id)} disabled={disconnecting === acc.id}
                            className="flex items-center gap-0.5 text-[11px] text-muted-foreground transition-colors hover:text-red-400">
                            {disconnecting === acc.id ? <Loader2 size={10} className="animate-spin" /> : <X size={10} />} Disconnect
                          </button>
                        </div>
                      </div>
                    </div>
                  ))}
                  <button onClick={() => connect(platform)} disabled={connecting === platform} title={HOW_TO_ADD[platform]}
                    className="group flex min-h-[72px] items-center justify-center gap-2 rounded-xl border border-dashed border-border bg-card/50 p-4 transition-colors hover:border-primary hover:bg-card disabled:opacity-50">
                    {connecting === platform ? <Loader2 className="h-5 w-5 animate-spin text-primary" /> : <Plus className="h-4 w-4 text-primary" />}
                    <span className="text-sm font-medium">{mine.length ? `Add another ${noun}` : `Connect ${platformMeta[platform].name}`}</span>
                  </button>
                </div>
                {mine.length > 0 && <p className="mt-1.5 text-[11px] text-muted-foreground">To add another {noun}: {HOW_TO_ADD[platform]}</p>}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
