import { useEffect, useState } from "react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { LinkedAccounts, type LinkedAccount } from "@/components/LinkedAccounts";
import { apiFetch } from "@/lib/apiClient";

const Accounts = () => {
  const [accounts, setAccounts] = useState<LinkedAccount[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = () => {
    setLoading(true);
    apiFetch<LinkedAccount[]>("/accounts")
      .then(setAccounts)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Could not load accounts"))
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  return (
    <DashboardLayout>
      <div className="mx-auto max-w-7xl px-6 py-8">
        <div className="relative overflow-hidden mb-8">
          <h1 className="text-3xl font-bold bg-gradient-to-r from-primary to-emerald-300 bg-clip-text text-transparent">
            Linked Accounts
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            Connect your YouTube and Facebook accounts. Publishing comes in a later phase — for now this lets Clipify see your channels/pages.
          </p>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">{error}</div>
        )}

        <LinkedAccounts
          accounts={accounts}
          loading={loading}
          onDisconnected={(id) => setAccounts((prev) => prev.filter((a) => a.id !== id))}
        />
      </div>
    </DashboardLayout>
  );
};

export default Accounts;
