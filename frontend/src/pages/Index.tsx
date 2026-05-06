import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { FileText, Mic, Sparkles, Share2, ChevronRight, Plus, History, SlidersHorizontal, Globe } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { useAuth } from "@/context/AuthContext";
import { getScriptHistory, getVoiceHistory } from "@/lib/firebase";

const Index = () => {
  const { user } = useAuth();
  const [scriptHistory,   setScriptHistory]   = useState<any[]>([]);
  const [voiceHistory,    setVoiceHistory]    = useState<any[]>([]);
  const [historyLoading,  setHistoryLoading]  = useState(true);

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
  }, [user]);

  return (
    <DashboardLayout>
      <div className="mx-auto max-w-7xl px-6 py-8 space-y-8">

        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-3xl font-bold">
              Welcome back, {user?.name?.split(" ")[0] ?? "Creator"} 👋
            </h1>
            <p className="text-muted-foreground mt-1">Ready to create your next viral video?</p>
          </div>
          <Link
            to="/input"
            className="inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2.5 text-sm font-medium text-primary-foreground hover:bg-primary/90 transition-colors"
          >
            <Plus className="h-4 w-4" /> New Project
          </Link>
        </div>

        {/* Quick Action Cards */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {/* Content Studio */}
          <div className="rounded-2xl border border-border bg-card p-6 hover:border-primary/30 transition-colors border-t-2 border-t-primary flex flex-col gap-4">
            <div className="flex items-center gap-3">
              <div className="rounded-lg bg-primary/10 p-2 text-primary"><FileText size={18} /></div>
              <div>
                <div className="flex items-center gap-2">
                  <h2 className="text-base font-semibold">Content Studio</h2>
                  <span className="rounded-full bg-primary/10 border border-primary/20 px-2 py-0.5 text-xs text-primary">Module 2</span>
                </div>
                <p className="text-xs text-muted-foreground mt-0.5">Start by entering your topic or importing content from any URL</p>
              </div>
            </div>
            <Link to="/input" className="mt-auto w-full rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground hover:bg-primary/90 transition-colors text-center">
              Open Content Studio →
            </Link>
          </div>

          {/* Script Engine */}
          <div className="rounded-2xl border border-border bg-card p-6 hover:border-primary/30 transition-colors border-t-2 border-t-primary flex flex-col gap-4">
            <div className="flex items-center gap-3">
              <div className="rounded-lg bg-primary/10 p-2 text-primary"><Sparkles size={18} /></div>
              <div>
                <div className="flex items-center gap-2">
                  <h2 className="text-base font-semibold">Script Engine</h2>
                  <span className="rounded-full bg-primary/10 border border-primary/20 px-2 py-0.5 text-xs text-primary">Module 3</span>
                </div>
                <p className="text-xs text-muted-foreground mt-0.5">Generate AI-powered scripts with hook variations using Gemini</p>
              </div>
            </div>
            <Link to="/script" className="mt-auto w-full rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground hover:bg-primary/90 transition-colors text-center">
              Open Script Engine →
            </Link>
          </div>

          {/* Voice Studio */}
          <div className="rounded-2xl border border-border bg-card p-6 hover:border-primary/30 transition-colors border-t-2 border-t-primary flex flex-col gap-4">
            <div className="flex items-center gap-3">
              <div className="rounded-lg bg-primary/10 p-2 text-primary"><Mic size={18} /></div>
              <div>
                <div className="flex items-center gap-2">
                  <h2 className="text-base font-semibold">Voice Studio</h2>
                  <span className="rounded-full bg-primary/10 border border-primary/20 px-2 py-0.5 text-xs text-primary">Module 4</span>
                </div>
                <p className="text-xs text-muted-foreground mt-0.5">Generate professional AI voiceovers with background music</p>
              </div>
            </div>
            <Link to="/voice" className="mt-auto w-full rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground hover:bg-primary/90 transition-colors text-center">
              Open Voice Studio →
            </Link>
          </div>
        </div>

        {/* Pipeline */}
        <div>
          <h2 className="text-lg font-semibold mb-4">Your Creation Pipeline</h2>
          <div className="flex items-center gap-2">
            {[
              { icon: FileText, label: "Input Content",   status: "M2 — Ready", ready: true  },
              { icon: Sparkles, label: "Generate Script", status: "M3 — Ready", ready: true  },
              { icon: Mic,      label: "Voice Production",status: "M4 — Ready", ready: true  },
              { icon: Share2,   label: "Publish",         status: "M9 — Coming Soon", ready: false },
            ].map(({ icon: Icon, label, status, ready }, i) => (
              <div key={label} className="flex items-center gap-2 flex-1">
                <div className={`rounded-xl border p-4 text-center flex-1 ${ready ? "border-primary/30 bg-primary/5" : "border-border bg-card"}`}>
                  <Icon size={18} className={`mx-auto mb-2 ${ready ? "text-primary" : "text-muted-foreground"}`} />
                  <p className={`text-xs font-medium ${ready ? "text-foreground" : "text-muted-foreground"}`}>{label}</p>
                  <p className={`text-xs mt-0.5 ${ready ? "text-primary" : "text-muted-foreground"}`}>{status}</p>
                </div>
                {i < 3 && <ChevronRight size={16} className="text-muted-foreground shrink-0" />}
              </div>
            ))}
          </div>
        </div>

        {/* Status Cards */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="rounded-xl border border-border bg-card p-4">
            <div className="flex items-center gap-2 mb-1">
              <span className="w-2 h-2 rounded-full bg-primary" />
              <p className="text-sm font-medium">3 Modules Ready</p>
            </div>
            <p className="text-xs text-muted-foreground">Input + Script + Voice complete</p>
          </div>
          <div className="rounded-xl border border-border bg-card p-4">
            <div className="flex items-center gap-2 mb-1">
              <span className="w-2 h-2 rounded-full bg-yellow-400" />
              <p className="text-sm font-medium">Integration Pending</p>
            </div>
            <p className="text-xs text-muted-foreground">Connect all 4 modules on Apr 28</p>
          </div>
          <div className="rounded-xl border border-border bg-card p-4">
            <div className="flex items-center gap-2 mb-1">
              <span className="w-2 h-2 rounded-full bg-blue-400" />
              <p className="text-sm font-medium">Integration Day</p>
            </div>
            <p className="text-xs text-muted-foreground">April 28 — Connect all modules</p>
          </div>
        </div>

        {/* Version History */}
        <div>
          <div className="flex items-center gap-2 mb-2">
            <div className="rounded-lg bg-primary/10 p-1.5 text-primary"><History size={16} /></div>
            <h2 className="text-lg font-semibold">Version History</h2>
          </div>
          <p className="text-sm text-muted-foreground mb-4">Your recent scripts and voiceovers</p>

          {historyLoading ? (
            <div className="rounded-xl border border-border bg-card p-6 text-center text-sm text-muted-foreground">
              Loading history...
            </div>
          ) : scriptHistory.length === 0 && voiceHistory.length === 0 ? (
            <div className="rounded-xl border border-dashed border-border bg-card/50 p-8 text-center">
              <History size={32} className="text-muted-foreground mx-auto mb-3" />
              <p className="text-sm font-medium">No history yet</p>
              <p className="text-xs text-muted-foreground mt-1">Your generated scripts and voiceovers will appear here</p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {scriptHistory.slice(0, 3).map((item: any) => (
                <div key={item.id} className="rounded-xl border border-border bg-card p-4 hover:border-primary/30 transition-colors">
                  <div className="flex items-center gap-2 mb-2">
                    <span className="rounded-full bg-primary/10 text-primary text-xs px-2 py-0.5">Script</span>
                    <span className="text-xs text-muted-foreground">{new Date(item.createdAt).toLocaleDateString()}</span>
                  </div>
                  <p className="text-sm font-medium truncate">{item.topic}</p>
                  <p className="text-xs text-muted-foreground mt-1">{item.word_count} words · {item.style} · {item.platform}</p>
                </div>
              ))}
              {voiceHistory.slice(0, 3).map((item: any) => (
                <div key={item.id} className="rounded-xl border border-border bg-card p-4 hover:border-primary/30 transition-colors">
                  <div className="flex items-center gap-2 mb-2">
                    <span className="rounded-full bg-primary/10 text-primary text-xs px-2 py-0.5">Voiceover</span>
                    <span className="text-xs text-muted-foreground">{new Date(item.createdAt).toLocaleDateString()}</span>
                  </div>
                  <p className="text-sm font-medium truncate">{item.script.slice(0, 60)}...</p>
                  <p className="text-xs text-muted-foreground mt-1">{item.tone} · {item.gender} · {item.format.toUpperCase()}</p>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* User Preferences */}
        <div>
          <div className="flex items-center gap-2 mb-4">
            <SlidersHorizontal size={18} className="text-foreground" />
            <h2 className="text-lg font-semibold">Your Preferences</h2>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="rounded-xl border border-border bg-card p-4 flex items-center gap-3">
              <div className="rounded-lg bg-primary/10 p-2 text-primary shrink-0"><Globe size={16} /></div>
              <div className="flex-1 min-w-0">
                <p className="text-xs text-muted-foreground">Language</p>
                <p className="text-sm font-medium text-primary">English</p>
              </div>
              <button className="text-xs text-primary hover:underline shrink-0">Change</button>
            </div>
            <div className="rounded-xl border border-border bg-card p-4 flex items-center gap-3">
              <div className="rounded-lg bg-primary/10 p-2 text-primary shrink-0"><FileText size={16} /></div>
              <div className="flex-1 min-w-0">
                <p className="text-xs text-muted-foreground">Script Style</p>
                <p className="text-sm font-medium text-primary">Storytelling</p>
              </div>
              <button className="text-xs text-primary hover:underline shrink-0">Change</button>
            </div>
            <div className="rounded-xl border border-border bg-card p-4 flex items-center gap-3">
              <div className="rounded-lg bg-primary/10 p-2 text-primary shrink-0"><Mic size={16} /></div>
              <div className="flex-1 min-w-0">
                <p className="text-xs text-muted-foreground">Voice</p>
                <p className="text-sm font-medium text-primary truncate">Jenny (Casual Female)</p>
              </div>
              <button className="text-xs text-primary hover:underline shrink-0">Change</button>
            </div>
          </div>
        </div>

      </div>
    </DashboardLayout>
  );
};

export default Index;
