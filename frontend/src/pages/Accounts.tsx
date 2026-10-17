import { useEffect, useState } from "react";
import { Link2 } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { PageHeader } from "@/components/PageHeader";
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
      <div className="flex h-full flex-col">
        <PageHeader
          icon={Link2}
          title="Linked Accounts"
          subtitle="Connect YouTube and Facebook so Clipify can publish for you"
        />

        <div className="flex-1 overflow-y-auto px-6 py-5 animate-in fade-in slide-in-from-bottom-1 duration-300">
          {error && (
            <div className="mb-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">{error}</div>
          )}

          <LinkedAccounts
            accounts={accounts}
            loading={loading}
            onDisconnected={(id) => setAccounts((prev) => prev.filter((a) => a.id !== id))}
          />
        </div>
      </div>
    </DashboardLayout>
  );
};

export default Accounts;
