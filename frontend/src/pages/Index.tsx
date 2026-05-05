import { Link } from "react-router-dom";
import { FileText, Mic, Sparkles, Share2, ChevronRight, Plus } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { useAuth } from "@/context/AuthContext";

const Index = () => {
  const { user } = useAuth();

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
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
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
            <Link
              to="/input"
              className="mt-auto w-full rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground hover:bg-primary/90 transition-colors text-center"
            >
              Open Content Studio →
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
            <Link
              to="/voice"
              className="mt-auto w-full rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground hover:bg-primary/90 transition-colors text-center"
            >
              Open Voice Studio →
            </Link>
          </div>
        </div>

        {/* Pipeline */}
        <div>
          <h2 className="text-lg font-semibold mb-4">Your Creation Pipeline</h2>
          <div className="flex items-center gap-2">
            {[
              { icon: FileText,  label: "Input Content",    status: "M2 — Ready",       ready: true  },
              { icon: Sparkles,  label: "Generate Script",  status: "M3 — Coming Soon", ready: false },
              { icon: Mic,       label: "Voice Production", status: "M4 — Ready",       ready: true  },
              { icon: Share2,    label: "Publish",          status: "M9 — Coming Soon", ready: false },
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
              <p className="text-sm font-medium">2 Modules Ready</p>
            </div>
            <p className="text-xs text-muted-foreground">Input + Voice production complete</p>
          </div>
          <div className="rounded-xl border border-border bg-card p-4">
            <div className="flex items-center gap-2 mb-1">
              <span className="w-2 h-2 rounded-full bg-yellow-400" />
              <p className="text-sm font-medium">1 Module In Progress</p>
            </div>
            <p className="text-xs text-muted-foreground">Script generation coming soon</p>
          </div>
          <div className="rounded-xl border border-border bg-card p-4">
            <div className="flex items-center gap-2 mb-1">
              <span className="w-2 h-2 rounded-full bg-blue-400" />
              <p className="text-sm font-medium">Integration Day</p>
            </div>
            <p className="text-xs text-muted-foreground">April 28 — Connect all modules</p>
          </div>
        </div>

      </div>
    </DashboardLayout>
  );
};

export default Index;
