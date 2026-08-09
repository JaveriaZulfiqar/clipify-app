import { useEffect, useState, useRef } from "react";
import { Link } from "react-router-dom";
import { FileText, Mic, Sparkles, Plus, History, SlidersHorizontal, Globe, BarChart3, ArrowRight } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { useAuth } from "@/context/AuthContext";
import { getScriptHistory, getVoiceHistory } from "@/lib/firebase";
import { apiFetch } from "@/lib/apiClient";
import { PreferencesDialog, type Preferences } from "@/components/PreferencesDialog";

const VOICE_DISPLAY: Record<string, string> = {
  "formal-male": "Guy (Formal Male)",
  "formal-female": "Aria (Formal Female)",
  "casual-male": "Andrew (Casual Male)",
  "casual-female": "Jenny (Casual Female)",
  "energetic-male": "Eric (Energetic Male)",
  "energetic-female": "Michelle (Energetic Female)",
};

const STARS = Array.from({ length: 28 }, (_, i) => ({
  id: i,
  top:  `${Math.random() * 100}%`,
  left: `${Math.random() * 100}%`,
  size: Math.random() * 2 + 1,
  delay: `${Math.random() * 4}s`,
  duration: `${2 + Math.random() * 3}s`,
}));

const Index = () => {
  const { user } = useAuth();
  const [scriptHistory,  setScriptHistory]  = useState<any[]>([]);
  const [voiceHistory,   setVoiceHistory]   = useState<any[]>([]);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [preferences, setPreferences] = useState<Preferences>({ language: "English", default_style: "storytelling", default_voice: "casual-female" });
  const [prefsOpen, setPrefsOpen] = useState(false);

  useEffect(() => {
    if (user) {
      const uid = btoa(user.email);
      Promise.all([getScriptHistory(uid), getVoiceHistory(uid)])
        .then(([scripts, voices]) => {
          setScriptHistory(scripts as any[]);
          setVoiceHistory(voices as any[]);
        })
        .catch(console.error)
        .finally(() => setHistoryLoading(false));
    }
    apiFetch<Preferences>("/preferences").then(setPreferences).catch(console.error);
  }, [user]);

  const getTimeOfDay = () => {
    const h = new Date().getHours();
    if (h >= 5 && h < 12) return { prefix: "Good", label: "Morning" };
    if (h >= 12 && h < 17) return { prefix: "Good", label: "Afternoon" };
    if (h >= 17 && h < 21) return { prefix: "Good", label: "Evening" };
    return { prefix: "Hello", label: "Night Owl" };
  };

  return (
    <DashboardLayout>
      <div className="min-h-screen mx-auto max-w-7xl px-6 py-8 space-y-8">

        {/* HERO HEADER */}
        <div className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-card via-card to-primary/5 border border-primary/20 p-8 shadow-lg shadow-primary/5">
          {/* ambient glows */}
          <div className="absolute top-0 right-0 w-72 h-72 bg-primary/8 rounded-full blur-3xl pointer-events-none" />
          <div className="absolute bottom-0 left-0 w-48 h-48 bg-primary/5 rounded-full blur-2xl pointer-events-none" />
          {/* shiny stars */}
          {STARS.map((s) => (
            <span
              key={s.id}
              className="absolute rounded-full bg-primary animate-pulse pointer-events-none"
              style={{
                top: s.top, left: s.left,
                width: s.size, height: s.size,
                animationDelay: s.delay,
                animationDuration: s.duration,
                opacity: 0.55,
                boxShadow: `0 0 ${s.size * 3}px ${s.size}px hsl(38 92% 50% / 0.6)`,
              }}
            />
          ))}
          <div className="relative flex flex-wrap items-start justify-between gap-6">
            <div>
              <h1 className="text-4xl font-bold">
                {getTimeOfDay().prefix} {getTimeOfDay().label}<br />
                <span className="text-primary">{user?.name?.split(" ")[0] ?? "Creator"}</span>
              </h1>
              <p className="text-muted-foreground mt-2 text-lg">What are we creating today?</p>
              <div className="flex gap-3 mt-4 flex-wrap">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-background px-3 py-1 text-xs text-muted-foreground">
                  <Sparkles size={11} /> {scriptHistory.length} Scripts Generated
                </span>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-background px-3 py-1 text-xs text-muted-foreground">
                  <Mic size={11} /> {voiceHistory.length} Voiceovers Made
                </span>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-background px-3 py-1 text-xs text-muted-foreground">
                  <span className="w-1.5 h-1.5 rounded-full bg-primary animate-pulse" /> Pipeline Active
                </span>
              </div>
            </div>
            <div className="flex flex-col items-center gap-3">
              {user?.picture ? (
                <img src={user.picture} alt={user.name} className="w-16 h-16 rounded-2xl border-2 border-primary/30 object-cover" />
              ) : (
                <div className="w-16 h-16 rounded-2xl border-2 border-primary/30 bg-primary/10 flex items-center justify-center text-2xl font-bold text-primary">
                  {user?.name?.charAt(0) ?? "?"}
                </div>
              )}
              <Link
                to="/input"
                className="relative inline-flex items-center gap-1.5 overflow-hidden rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground shadow-md shadow-primary/40 hover:brightness-110 hover:shadow-primary/60 active:scale-95 transition-all before:absolute before:inset-0 before:bg-gradient-to-b before:from-white/15 before:to-transparent before:pointer-events-none"
              >
                <Plus size={13} /> New Project
              </Link>
            </div>
          </div>
        </div>

        {/* MODULE CARDS */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {[
            { step: "01", icon: FileText, title: "Content Studio",  badge: "Module 2", desc: "Start by entering your topic or importing content from any URL", to: "/input"  },
            { step: "02", icon: Sparkles, title: "Script Engine",   badge: "Module 3", desc: "Generate AI-powered scripts with hook variations using Llama 3.3", to: "/script" },
            { step: "03", icon: Mic,      title: "Voice Studio",    badge: "Module 4", desc: "Generate professional AI voiceovers with background music",       to: "/voice"  },
          ].map(({ step, icon: Icon, title, badge, desc, to }) => (
            <div key={step} className="group relative overflow-hidden rounded-2xl border border-border bg-card p-6 hover:border-primary/40 transition-all hover:shadow-lg hover:shadow-primary/5">
              <div className="absolute top-0 right-0 w-32 h-32 bg-primary/5 rounded-full blur-2xl pointer-events-none" />
              <span className="absolute top-4 right-4 text-xs text-muted-foreground/50 font-mono">{step}</span>
              <div className="w-12 h-12 rounded-xl bg-primary/10 flex items-center justify-center text-primary mb-4 group-hover:bg-primary/20 transition-colors">
                <Icon size={22} />
              </div>
              <div className="flex items-center gap-2 mb-1">
                <h2 className="text-lg font-semibold">{title}</h2>
                <span className="rounded-full bg-primary/10 border border-primary/20 px-2 py-0.5 text-xs text-primary">{badge}</span>
              </div>
              <p className="text-sm text-muted-foreground leading-relaxed mb-6">{desc}</p>
              <Link to={to} className="flex items-center gap-2 text-sm font-medium text-primary group-hover:gap-3 transition-all">
                Open <ArrowRight size={14} />
              </Link>
            </div>
          ))}
        </div>

        {/* TWO-COLUMN LAYOUT */}
        <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">

          {/* LEFT — Recent Activity */}
          <div className="lg:col-span-3 rounded-2xl border border-border bg-card overflow-hidden">
            <div className="flex items-center justify-between p-6 border-b border-border">
              <div className="flex items-center gap-3">
                <div className="rounded-lg bg-primary/10 p-1.5 text-primary"><History size={16} /></div>
                <h2 className="text-base font-semibold">Recent Activity</h2>
              </div>
              <span className="text-xs text-muted-foreground">{scriptHistory.length + voiceHistory.length} total</span>
            </div>
            <div className="p-6">
              {historyLoading ? (
                <p className="text-sm text-muted-foreground text-center py-8">Loading history...</p>
              ) : scriptHistory.length === 0 && voiceHistory.length === 0 ? (
                <div className="text-center py-12">
                  <History size={32} className="text-muted-foreground/30 mx-auto mb-3" />
                  <p className="text-sm font-medium">No history yet</p>
                  <p className="text-xs text-muted-foreground mt-1">Your generated scripts and voiceovers will appear here</p>
                </div>
              ) : (
                <div className="space-y-3">
                  {scriptHistory.slice(0, 3).map((item: any) => (
                    <div key={item.id} className="group flex items-center gap-4 rounded-xl border border-border hover:border-l-primary border-l-2 border-l-transparent bg-card p-4 hover:border-primary/20 transition-colors">
                      <div className="rounded-lg bg-primary/10 p-2 text-primary shrink-0"><Sparkles size={14} /></div>
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 mb-0.5">
                          <span className="rounded-full bg-primary/10 text-primary text-xs px-2 py-0.5">Script</span>
                          <span className="text-xs text-muted-foreground">{new Date(item.createdAt).toLocaleDateString()}</span>
                        </div>
                        <p className="text-sm font-medium truncate">{item.topic}</p>
                        <p className="text-xs text-muted-foreground">{item.word_count} words · {item.style} · {item.platform}</p>
                      </div>
                      <ArrowRight size={14} className="text-muted-foreground opacity-0 group-hover:opacity-100 transition-opacity shrink-0" />
                    </div>
                  ))}
                  {voiceHistory.slice(0, 3).map((item: any) => (
                    <div key={item.id} className="group flex items-center gap-4 rounded-xl border border-border hover:border-l-primary border-l-2 border-l-transparent bg-card p-4 hover:border-primary/20 transition-colors">
                      <div className="rounded-lg bg-primary/10 p-2 text-primary shrink-0"><Mic size={14} /></div>
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 mb-0.5">
                          <span className="rounded-full bg-primary/10 text-primary text-xs px-2 py-0.5">Voiceover</span>
                          <span className="text-xs text-muted-foreground">{new Date(item.createdAt).toLocaleDateString()}</span>
                        </div>
                        <p className="text-sm font-medium truncate">{item.script.slice(0, 60)}...</p>
                        <p className="text-xs text-muted-foreground">{item.tone} · {item.gender} · {item.format.toUpperCase()}</p>
                      </div>
                      <ArrowRight size={14} className="text-muted-foreground opacity-0 group-hover:opacity-100 transition-opacity shrink-0" />
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* RIGHT COLUMN */}
          <div className="lg:col-span-2 flex flex-col gap-6">

            {/* Quick Stats */}
            <div className="rounded-2xl border border-border bg-card p-6">
              <div className="flex items-center gap-2 mb-4">
                <div className="rounded-lg bg-primary/10 p-1.5 text-primary"><BarChart3 size={16} /></div>
                <h2 className="text-base font-semibold">Your Stats</h2>
              </div>
              <div className="space-y-0">
                {[
                  { label: "Scripts Generated",  value: String(scriptHistory.length) },
                  { label: "Voiceovers Created",  value: String(voiceHistory.length)  },
                  { label: "Pipeline Status",     value: "Active", green: true         },
                  { label: "Account",             value: user?.email?.split("@")[0] ?? "—", truncate: true },
                ].map(({ label, value, green, truncate }) => (
                  <div key={label} className="flex items-center justify-between py-2.5 border-b border-border last:border-0">
                    <span className="text-sm text-muted-foreground">{label}</span>
                    <span className={`text-sm font-medium ${green ? "text-primary" : "text-foreground"} ${truncate ? "truncate max-w-[120px]" : ""}`}>{value}</span>
                  </div>
                ))}
              </div>
            </div>

            {/* Preferences */}
            <div className="rounded-2xl border border-border bg-card p-6">
              <div className="flex items-center gap-2 mb-4">
                <div className="rounded-lg bg-primary/10 p-1.5 text-primary"><SlidersHorizontal size={16} /></div>
                <h2 className="text-base font-semibold">Preferences</h2>
              </div>
              <div className="space-y-0">
                {[
                  { icon: Globe,     label: "Language",     value: preferences.language ?? "English" },
                  { icon: FileText,  label: "Script Style", value: preferences.default_style
                      ? preferences.default_style.charAt(0).toUpperCase() + preferences.default_style.slice(1)
                      : "Storytelling" },
                  { icon: Mic,       label: "Voice",        value: VOICE_DISPLAY[preferences.default_voice ?? ""] ?? "Jenny (Casual Female)" },
                ].map(({ icon: Icon, label, value }) => (
                  <div key={label} className="flex items-center justify-between py-3 border-b border-border last:border-0">
                    <div className="flex items-center gap-2">
                      <Icon size={14} className="text-muted-foreground" />
                      <span className="text-sm text-muted-foreground">{label}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium text-primary">{value}</span>
                      <button onClick={() => setPrefsOpen(true)} className="text-xs text-muted-foreground hover:text-primary transition-colors">Edit</button>
                    </div>
                  </div>
                ))}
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
