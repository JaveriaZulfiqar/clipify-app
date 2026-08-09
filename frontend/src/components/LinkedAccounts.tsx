import { useState } from "react";
import { Plus, Youtube, Facebook, X, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { apiFetch } from "@/lib/apiClient";

export interface LinkedAccount {
  id: string;
  platform: string;
  external_page_id: string;
  display_name: string | null;
  scopes: string | null;
}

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
      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-lg font-semibold">Linked Accounts</h2>
      </div>

      {error && (
        <div className="mb-4 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-400">{error}</div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {(["youtube", "facebook"] as const).map((platform) => {
          const Icon = platformMeta[platform].icon;
          return (
            <button
              key={platform}
              onClick={() => connect(platform)}
              disabled={connecting === platform}
              className="group flex items-center justify-center gap-2 rounded-xl border border-dashed border-border bg-card/50 p-5 min-h-[80px] hover:border-primary hover:bg-card transition-colors disabled:opacity-50"
            >
              {connecting === platform ? (
                <Loader2 className="h-5 w-5 animate-spin text-primary" />
              ) : (
                <div className="flex h-10 w-10 items-center justify-center rounded-full bg-primary/10 text-primary group-hover:bg-primary group-hover:text-primary-foreground transition-colors">
                  <Icon className="h-5 w-5" />
                </div>
              )}
              <span className="text-sm font-medium">Connect {platformMeta[platform].name}</span>
              <Plus className="h-4 w-4 text-muted-foreground" />
            </button>
          );
        })}
      </div>

      {loading ? (
        <p className="text-sm text-muted-foreground text-center py-8">Loading accounts…</p>
      ) : accounts.length === 0 ? (
        <p className="text-sm text-muted-foreground mt-4">No accounts connected yet.</p>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 mt-4">
          {accounts.map((acc) => {
            const meta = platformMeta[acc.platform];
            const Icon = meta?.icon ?? Youtube;
            return (
              <div
                key={acc.id}
                className="flex items-center gap-3 rounded-xl border border-border bg-card p-4 hover:border-primary/40 transition-colors"
              >
                <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-secondary">
                  <Icon className="h-5 w-5 text-foreground" />
                </div>
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium truncate">{acc.display_name ?? meta?.name ?? acc.platform}</p>
                  <p className="text-xs text-muted-foreground truncate">{meta?.name ?? acc.platform}</p>
                </div>
                <div className="flex flex-col items-end gap-1">
                  <span className={cn("h-2 w-2 rounded-full", "bg-status-online shadow-[0_0_8px_hsl(var(--status-online))]")} />
                  <button
                    onClick={() => disconnect(acc.id)}
                    disabled={disconnecting === acc.id}
                    className="text-[10px] text-muted-foreground hover:text-red-400 transition-colors flex items-center gap-0.5"
                  >
                    {disconnecting === acc.id ? <Loader2 size={10} className="animate-spin" /> : <X size={10} />} Disconnect
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
