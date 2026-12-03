import { useEffect } from "react";
import { Sparkles, FileText, Mic, Film, Crop, Send, LayoutTemplate, ArrowRight } from "lucide-react";
import { apiUrl } from "@/lib/apiClient";

const handleGoogleSignIn = () => {
  window.location.href = apiUrl("/auth/login");
};

// Mirrors AppSidebar's "Create" section exactly — the landing page previews
// the real pipeline a signed-in user sees, not separate marketing copy.
const PIPELINE_STEPS = [
  { icon: LayoutTemplate, title: "Templates",      desc: "Start from a proven format instead of a blank page" },
  { icon: FileText,       title: "Content Studio",  desc: "Enter a topic or import from any URL" },
  { icon: Sparkles,       title: "Script Engine",   desc: "AI scripts with hook variations, 6 styles" },
  { icon: Mic,            title: "Voice Studio",    desc: "Professional AI voiceovers, background music" },
  { icon: Film,           title: "Video Assembly",  desc: "Stock footage, captions, and pacing, assembled" },
  { icon: Crop,           title: "Export & Publish", desc: "Cross-post formats, straight to YouTube or Facebook" },
];

const Login = () => {
  // The landing page always renders in light theme, independent of whatever
  // in-app preference a returning user has set in Settings — restored on
  // unmount so the choice they made after logging in isn't clobbered.
  useEffect(() => {
    const hadDark = document.documentElement.classList.contains("dark");
    document.documentElement.classList.remove("dark");
    return () => {
      if (hadDark) document.documentElement.classList.add("dark");
    };
  }, []);

  return (
    <div className="flex h-dvh w-full flex-col overflow-hidden bg-background text-foreground">
      {/* Header — same shrink-0/border-b/px-6/py-3.5 shell as PageHeader uses
          on every authenticated page. */}
      <header className="shrink-0 border-b border-border bg-background/95 px-6 py-3.5">
        <div className="mx-auto flex max-w-5xl items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary">
              <Sparkles className="h-4 w-4 text-primary-foreground" />
            </div>
            <span className="text-lg font-semibold tracking-tight">CLIPIFY</span>
            <span className="ml-1 rounded-full bg-primary/10 px-2 py-0.5 text-xs text-primary">beta</span>
          </div>
          <button
            onClick={handleGoogleSignIn}
            className="relative flex items-center gap-1.5 overflow-hidden rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground shadow-md shadow-primary/30 hover:brightness-110 active:scale-95 transition-all before:absolute before:inset-0 before:bg-gradient-to-b before:from-white/15 before:to-transparent before:pointer-events-none"
          >
            Sign in with Google
          </button>
        </div>
      </header>

      <div className="flex-1 overflow-y-auto px-6 py-8 animate-in fade-in slide-in-from-bottom-1 duration-300">
        <div className="mx-auto max-w-5xl">
          {/* Hero — PageHeader's gradient-title treatment, scaled up for a
              landing moment but not the old 6xl-8xl marketing-page scale. */}
          <div className="mx-auto mb-10 max-w-xl text-center">
            <h1 className="font-display text-3xl font-bold tracking-tight bg-gradient-to-r from-primary to-accent-2 bg-clip-text text-transparent md:text-4xl">
              Turn any idea into a viral reel
            </h1>
            <p className="mt-3 text-sm text-muted-foreground">
              Topic to published video in one pipeline — script, voice, footage, captions, and publishing, handled by AI.
            </p>
            <button
              onClick={handleGoogleSignIn}
              className="relative mt-6 inline-flex items-center gap-2 overflow-hidden rounded-lg bg-primary px-5 py-2.5 text-sm font-semibold text-primary-foreground shadow-md shadow-primary/30 hover:brightness-110 active:scale-95 transition-all before:absolute before:inset-0 before:bg-gradient-to-b before:from-white/15 before:to-transparent before:pointer-events-none"
            >
              Start Creating <ArrowRight size={15} />
            </button>
            {typeof window !== "undefined" && new URLSearchParams(window.location.search).has("expired") && (
              <p role="status" className="mx-auto mt-4 max-w-sm rounded-lg border border-border bg-secondary px-3 py-2 text-xs text-foreground">
                Your sign-in ran out (it lasts 24 hours). Sign in again to carry on; your projects are saved.
              </p>
            )}
            {typeof window !== "undefined" && new URLSearchParams(window.location.search).has("full") && (
              <p role="status" className="mx-auto mt-4 max-w-sm rounded-lg border border-border bg-secondary px-3 py-2 text-xs text-foreground">
                Clipify is in a limited beta and every place is taken right now. Existing users can still sign in; new sign-ups open when places free up.
              </p>
            )}
            <p className="mt-3 text-xs text-muted-foreground">Free to use while in beta · Sign in with your Google account</p>
          </div>

          {/* Pipeline preview — identical card class to Index.tsx's module
              cards and RecentProjects' project cards. */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {PIPELINE_STEPS.map(({ icon: Icon, title, desc }) => (
              <div
                key={title}
                className="rounded-xl border border-border bg-card p-5 hover:border-primary/40 hover:bg-card-hover transition-all"
              >
                <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-lg bg-primary/10 text-primary">
                  <Icon size={18} />
                </div>
                <h2 className="mb-1 text-sm font-semibold">{title}</h2>
                <p className="text-xs leading-relaxed text-muted-foreground">{desc}</p>
              </div>
            ))}
          </div>

          <footer className="mt-10 flex items-center justify-center gap-4 text-xs text-muted-foreground">
            <span>© 2026 CLIPIFY</span>
            <a href="/privacy" className="underline hover:text-foreground">Privacy</a>
            <a href="/terms" className="underline hover:text-foreground">Terms</a>
          </footer>
        </div>
      </div>
    </div>
  );
};

export default Login;
