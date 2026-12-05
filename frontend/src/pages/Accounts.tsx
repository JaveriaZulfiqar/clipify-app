import { useEffect, useState } from "react";
import { Link2 } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { PageHeader } from "@/components/PageHeader";
import { LinkedAccounts, type LinkedAccount } from "@/components/LinkedAccounts";
import { apiFetch } from "@/lib/apiClient";

const FACEBOOK_PROBLEMS: Record<string, string> = {
  no_page_selected: "Facebook connected, but no Page was shared with Clipify. Clipify has reset the link, so press Connect Facebook again: this time Facebook will show the screens where you tick your Page (or Select all). You must be a full-control admin of the Page.",
  pages_declined: "Facebook was told not to share your Pages. Try again and approve the Page permissions on the screens that follow.",
  no_permissions: "Facebook did not grant Clipify any Page permission. In Facebook, open Settings → Business integrations, remove Clipify, then connect again and approve everything.",
};

const Accounts = () => {
  const facebookProblem = FACEBOOK_PROBLEMS[new URLSearchParams(window.location.search).get("facebook_error") ?? ""];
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
          {facebookProblem && (
            <div className="mb-4 rounded-lg border border-amber-500/30 bg-amber-500/10 p-4 text-sm text-amber-600">{facebookProblem}</div>
          )}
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
