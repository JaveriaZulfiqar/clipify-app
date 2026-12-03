import { useState } from "react";
import { Trash2, Loader2 } from "lucide-react";
import { apiFetch } from "@/lib/apiClient";
import { useAuth } from "@/context/AuthContext";

/** "Delete my account and data". The person types their own email first, so it cannot happen by a stray tap. Videos already posted to
 * YouTube are not touched: they belong to the channel. */
export function DeleteAccount({ className = "" }: { className?: string }) {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const matches = !!user?.email && typed.trim().toLowerCase() === user.email.toLowerCase();

  const remove = async () => {
    setBusy(true);
    setError("");
    try {
      await apiFetch("/auth/me", { method: "DELETE", body: JSON.stringify({ confirm_email: typed.trim() }) });
      try { localStorage.clear(); } catch { /* storage blocked */ }
      window.location.assign("/login");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not delete the account");
      setBusy(false);
    }
  };

  return (
    <div className={className}>
      <div className="mb-1 flex items-center gap-2">
        <Trash2 size={14} className="text-destructive" />
        <h2 className="text-sm font-semibold">Delete my account and data</h2>
      </div>
      <p className="text-xs text-muted-foreground">
        Removes your projects, scripts, voices, videos, thumbnails, publishing history and connected channels from Clipify, and revokes
        Clipify's access to your Google account. Videos already posted to YouTube stay on your channel. This cannot be undone.
      </p>
      {!open ? (
        <button onClick={() => setOpen(true)} className="mt-3 rounded-lg border border-destructive/50 px-3 py-1.5 text-xs font-semibold text-destructive hover:bg-destructive/10">
          Delete my account…
        </button>
      ) : (
        <div className="mt-3 rounded-lg border border-border bg-secondary/40 p-3">
          <label className="mb-1.5 block text-xs text-muted-foreground">Type your email ({user?.email}) to confirm</label>
          <input
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            autoComplete="off"
            className="mb-2 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary"
          />
          <div className="flex gap-2">
            <button
              onClick={remove}
              disabled={!matches || busy}
              className="flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-destructive px-3 py-1.5 text-xs font-semibold text-destructive-foreground hover:brightness-110 disabled:opacity-40"
            >
              {busy && <Loader2 size={12} className="animate-spin" />} Delete everything
            </button>
            <button onClick={() => { setOpen(false); setTyped(""); setError(""); }} className="rounded-lg border border-border px-3 py-1.5 text-xs text-muted-foreground hover:text-foreground">
              Cancel
            </button>
          </div>
          {error && <p className="mt-2 text-xs text-red-400">{error}</p>}
        </div>
      )}
    </div>
  );
}
