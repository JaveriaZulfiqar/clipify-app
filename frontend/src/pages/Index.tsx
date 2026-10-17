import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  FileText, Mic, Sparkles, Plus, History, SlidersHorizontal, Globe, ArrowRight, Workflow,
  LayoutDashboard, Send, PlayCircle, Link2, Youtube, Facebook, Loader2, Sun, Moon,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { DashboardLayout } from "@/components/DashboardLayout";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState } from "@/components/EmptyState";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/context/AuthContext";
import { useTheme } from "@/context/ThemeContext";
import { getScriptHistory, getVoiceHistory } from "@/lib/firebase";
import { apiFetch } from "@/lib/apiClient";
import { PreferencesDialog, type Preferences } from "@/components/PreferencesDialog";
import type { ProjectSummary } from "@/components/RecentProjects";

interface LinkedAccountLite {
  id: string;
  platform: string;
  display_name: string | null;
  needs_reauth: boolean;
}

const PLATFORM_META: Record<string, { name: string; icon: typeof Youtube }> = {
  youtube: { name: "YouTube", icon: Youtube },
  facebook: { name: "Facebook", icon: Facebook },
};
const ALL_PLATFORMS = ["youtube", "facebook"] as const;

const VOICE_DISPLAY: Record<string, string> = {
  "formal-male": "Guy (Formal Male)",
  "formal-female": "Aria (Formal Female)",
  "casual-male": "Andrew (Casual Male)",
  "casual-female": "Jenny (Casual Female)",
  "energetic-male": "Eric (Energetic Male)",
  "energetic-female": "Michelle (Energetic Female)",
};

const Index = () => {
  const { user } = useAuth();
  const { theme, setTheme } = useTheme();
  const [scriptHistory,  setScriptHistory]  = useState<any[]>([]);
  const [voiceHistory,   setVoiceHistory]   = useState<any[]>([]);
  const [projects,       setProjects]       = useState<ProjectSummary[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [preferences, setPreferences] = useState<Preferences>({ language: "English", default_style: "storytelling", default_voice: "casual-female" });
  const [prefsOpen, setPrefsOpen] = useState(false);
  const [accounts, setAccounts] = useState<LinkedAccountLite[]>([]);
  const [accountsLoading, setAccountsLoading] = useState(true);
  const [connecting, setConnecting] = useState<string | null>(null);

  useEffect(() => {
    if (user) {
      const uid = btoa(user.email);
      Promise.all([getScriptHistory(uid), getVoiceHistory(uid)])
        .then(([scripts, voices]) => {
          setScriptHistory(scripts as any[]);
          setVoiceHistory(voices as any[]);
        })
        .catch(console.error);
    }
    apiFetch<Preferences>("/preferences").then(setPreferences).catch(console.error);
    apiFetch<ProjectSummary[]>("/projects")
      .then(setProjects)
      .catch(console.error)
      .finally(() => setProjectsLoading(false));
    apiFetch<LinkedAccountLite[]>("/accounts")
      .then(setAccounts)
      .catch(console.error)
      .finally(() => setAccountsLoading(false));
  }, [user]);

  const connectAccount = async (platform: "youtube" | "facebook") => {
    setConnecting(platform);
    try {
      const { redirect_url } = await apiFetch<{ redirect_url: string }>(`/accounts/${platform}/connect`, { method: "POST" });
      window.location.href = redirect_url;
    } catch (e: unknown) {
      console.error(e);
      setConnecting(null);
    }
  };

  const getTimeOfDay = () => {
    const h = new Date().getHours();
    if (h >= 5 && h < 12) return { prefix: "Good", label: "Morning" };
    if (h >= 12 && h < 17) return { prefix: "Good", label: "Afternoon" };
    if (h >= 17 && h < 21) return { prefix: "Good", label: "Evening" };
    return { prefix: "Hello", label: "Night Owl" };
  };
  const { prefix, label } = getTimeOfDay();
  const firstName = user?.name?.split(" ")[0] ?? "Creator";

  return (
    <DashboardLayout>
      <div className="flex h-full flex-col">
        <PageHeader
          icon={LayoutDashboard}
          title={`${prefix} ${label}, ${firstName}`}
          subtitle="What are we creating today?"
          size="lg"
          actions={
            <>
              <button
                onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
                title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
                aria-label="Toggle theme"
                className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-border bg-card text-muted-foreground hover:border-primary/40 hover:text-primary active:scale-95 transition-all"
              >
                {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
              </button>
              <Link
                to="/input"
                className="relative inline-flex items-center gap-1.5 overflow-hidden rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground shadow-md shadow-primary/30 hover:brightness-110 active:scale-95 transition-all before:absolute before:inset-0 before:bg-gradient-to-b before:from-white/15 before:to-transparent before:pointer-events-none"
              >
                <Plus size={13} /> New Project
              </Link>
            </>
          }
        />

        <div className="flex-1 overflow-y-auto px-6 py-5 animate-in fade-in slide-in-from-bottom-1 duration-300">
          {/* Quick stat chips — Published pulled from real publish history now,
              not just pipeline (script/voice/assembly) completion. */}
          <div className="flex flex-wrap gap-2 mb-5">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-3 py-1 text-xs text-muted-foreground">
              <Sparkles size={11} className="text-primary" /> {scriptHistory.length} Scripts Generated
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-3 py-1 text-xs text-muted-foreground">
              <Mic size={11} className="text-primary" /> {voiceHistory.length} Voiceovers Made
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-3 py-1 text-xs text-muted-foreground">
              <Send size={11} className="text-accent-2" /> {projects.filter((p) => p.published_platforms.length > 0).length} Published
            </span>
          </div>

          {/* Resume card — the sidebar's "Create" section already covers
              every pipeline stage as nav links, so this doesn't repeat that
              as a second set of cards; it surfaces the one thing worth
              acting on right now: picking up the most recent project. */}
          {!projectsLoading && projects.length > 0 && (
            <Link
              to={`/pipeline/${projects[0].id}`}
              className="group relative flex items-center gap-4 overflow-hidden rounded-xl border border-border bg-card p-5 mb-5 hover:border-primary/40 hover:bg-card-hover transition-all"
            >
              <div className="w-11 h-11 shrink-0 rounded-lg bg-primary/10 flex items-center justify-center text-primary">
                <PlayCircle size={20} />
              </div>
              <div className="min-w-0 flex-1">
                <p className="text-xs text-muted-foreground mb-0.5">Continue where you left off</p>
                <h2 className="text-sm font-semibold truncate">{projects[0].title}</h2>
                <p className="text-xs text-muted-foreground mt-0.5 capitalize">
                  {projects[0].current_stage ?? "input"} stage · {projects[0].platform === "youtube" ? "YouTube Shorts" : "Facebook Reels"}
                </p>
              </div>
              <span className="flex items-center gap-1.5 text-xs font-medium text-primary group-hover:gap-2.5 transition-all shrink-0">
                Resume <ArrowRight size={12} />
              </span>
            </Link>
          )}

          {/* Two-column: Recent Projects + side panel */}
          <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
            <div className="lg:col-span-3 rounded-xl border border-border bg-card overflow-hidden flex flex-col">
              <div className="flex items-center justify-between px-5 py-3.5 border-b border-border shrink-0">
                <div className="flex items-center gap-2.5">
                  <div className="rounded-lg bg-primary/10 p-1.5 text-primary"><History size={14} /></div>
                  <h2 className="text-sm font-semibold">Recent Projects</h2>
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-xs text-muted-foreground">{projects.length} total</span>
                  {projects.length > 0 && (
                    <Link to="/projects" className="text-xs text-primary hover:underline">View all</Link>
                  )}
                </div>
              </div>
              <div className="p-4 max-h-72 overflow-y-auto">
                {projectsLoading ? (
                  <div className="flex flex-col gap-2.5">
                    {[0, 1, 2].map((i) => <Skeleton key={i} className="h-16 w-full rounded-lg" />)}
                  </div>
                ) : projects.length === 0 ? (
                  <EmptyState
                    icon={History}
                    title="No projects yet"
                    description="Start one from Content Studio and it'll show up here — click back in any time to pick up where you left off."
                  />
                ) : (
                  <div className="flex flex-col gap-2">
                    {projects.slice(0, 5).map((p) => (
                      <Link
                        key={p.id}
                        to={`/pipeline/${p.id}`}
                        className="group flex items-center gap-3 rounded-lg border border-transparent hover:border-primary/20 hover:bg-card-hover p-3 transition-colors"
                      >
                        <div className="rounded-lg bg-primary/10 p-2 text-primary shrink-0"><Workflow size={13} /></div>
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2 mb-0.5">
                            <span className="rounded-full bg-primary/10 text-primary text-xs px-2 py-0.5">
                              {p.current_stage ?? "input"}
                            </span>
                            <span className="text-xs text-muted-foreground">{new Date(p.updated_at).toLocaleDateString()}</span>
                          </div>
                          <p className="text-sm font-medium truncate">{p.title}</p>
                          <p className="text-xs text-muted-foreground">{p.platform === "youtube" ? "YouTube Shorts" : "Facebook Reels"} · {p.status ?? "pending"}</p>
                        </div>
                        <ArrowRight size={13} className="text-muted-foreground opacity-0 group-hover:opacity-100 transition-opacity shrink-0" />
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            </div>

            <div className="lg:col-span-2 flex flex-col gap-4">
              <div className="rounded-xl border border-border bg-card p-4">
                <div className="flex items-center justify-between mb-3">
                  <div className="flex items-center gap-2">
                    <div className="rounded-lg bg-primary/10 p-1.5 text-primary"><Link2 size={14} /></div>
                    <h2 className="text-sm font-semibold">Connected Accounts</h2>
                  </div>
                  {accounts.length > 0 && <Link to="/accounts" className="text-xs text-primary hover:underline">Manage</Link>}
                </div>

                {accountsLoading ? (
                  <div className="space-y-2">
                    {[0, 1].map((i) => <Skeleton key={i} className="h-10 w-full rounded-lg" />)}
                  </div>
                ) : (
                  <div className="space-y-2">
                    {accounts.map((acc) => {
                      const meta = PLATFORM_META[acc.platform];
                      const Icon = meta?.icon ?? Youtube;
                      return (
                        <div key={acc.id} className="flex items-center gap-2.5 rounded-lg border border-border px-3 py-2">
                          <Icon size={14} className="text-foreground shrink-0" />
                          <span className="flex-1 min-w-0 truncate text-xs font-medium">{acc.display_name ?? meta?.name ?? acc.platform}</span>
                          <span
                            className={cn(
                              "h-1.5 w-1.5 shrink-0 rounded-full",
                              acc.needs_reauth ? "bg-amber-400" : "bg-status-online shadow-[0_0_6px_hsl(var(--status-online))]",
                            )}
                            title={acc.needs_reauth ? "Reconnect needed" : "Connected"}
                          />
                        </div>
                      );
                    })}

                    {ALL_PLATFORMS.filter((p) => !accounts.some((a) => a.platform === p)).map((platform) => {
                      const meta = PLATFORM_META[platform];
                      const Icon = meta.icon;
                      return (
                        <button
                          key={platform}
                          onClick={() => connectAccount(platform)}
                          disabled={connecting === platform}
                          className="flex w-full items-center gap-2.5 rounded-lg border border-dashed border-border px-3 py-2 text-xs text-muted-foreground hover:border-primary hover:text-primary transition-colors disabled:opacity-50"
                        >
                          {connecting === platform ? <Loader2 size={14} className="animate-spin shrink-0" /> : <Plus size={14} className="shrink-0" />}
                          <Icon size={13} className="shrink-0" /> Connect {meta.name}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>

              <div className="rounded-xl border border-border bg-card p-4">
                <div className="flex items-center justify-between mb-3">
                  <div className="flex items-center gap-2">
                    <div className="rounded-lg bg-primary/10 p-1.5 text-primary"><SlidersHorizontal size={14} /></div>
                    <h2 className="text-sm font-semibold">Preferences</h2>
                  </div>
                  <button onClick={() => setPrefsOpen(true)} className="text-xs text-primary hover:underline">Edit</button>
                </div>
                <div className="space-y-0">
                  {[
                    { icon: Globe,     label: "Language",     value: preferences.language ?? "English" },
                    { icon: FileText,  label: "Script Style", value: preferences.default_style
                        ? preferences.default_style.charAt(0).toUpperCase() + preferences.default_style.slice(1)
                        : "Storytelling" },
                    { icon: Mic,       label: "Voice",        value: VOICE_DISPLAY[preferences.default_voice ?? ""] ?? "Jenny (Casual Female)" },
                  ].map(({ icon: Icon, label, value }) => (
                    <div key={label} className="flex items-center justify-between py-2.5 border-b border-border last:border-0">
                      <div className="flex items-center gap-2">
                        <Icon size={12} className="text-muted-foreground" />
                        <span className="text-xs text-muted-foreground">{label}</span>
                      </div>
                      <span className="text-xs font-medium text-primary">{value}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <PreferencesDialog
        open={prefsOpen}
        onOpenChange={setPrefsOpen}
        preferences={preferences}
        onSaved={setPreferences}
      />
    </DashboardLayout>
  );
};

export default Index;
