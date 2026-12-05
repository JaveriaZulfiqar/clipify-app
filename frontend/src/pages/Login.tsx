import { useEffect } from "react";
import { Sparkles, FileText, Mic, Film, Crop, Send, LayoutTemplate, ArrowRight } from "lucide-react";
import { apiUrl } from "@/lib/apiClient";
import { LandingArt, Wave } from "@/components/LandingArt";

const STICKERS = ["No editing skills needed", "Urdu and English voices", "Free while in beta"];
// Each step card gets its own soft tint so the six read as a colourful strip, not a grid of identical boxes.
const TINTS = ["bg-[#dbeafe]", "bg-[#d1fae5]", "bg-[#e0f2fe]", "bg-[#ccfbf1]", "bg-[#e0e7ff]", "bg-[#dcfce7]"];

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

  const params = typeof window !== "undefined" ? new URLSearchParams(window.location.search) : null;

  return (
    <div className="flex h-dvh w-full flex-col overflow-hidden app-ambient text-foreground">
      <header className="shrink-0 border-b border-border bg-background/60 px-6 py-3.5 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary">
              <Sparkles className="h-4 w-4 text-primary-foreground" />
            </div>
            <span className="text-lg font-semibold tracking-tight">CLIPIFY</span>
            <span className="ml-1 rounded-full bg-accent-3/20 px-2 py-0.5 text-xs font-semibold text-accent-2">beta</span>
          </div>
          <button
            onClick={handleGoogleSignIn}
            className="flex items-center gap-1.5 rounded-full bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground shadow-md shadow-primary/25 transition-all hover:brightness-110 active:scale-95"
          >
            Sign in with Google
          </button>
        </div>
      </header>

      <div className="flex-1 overflow-y-auto animate-in fade-in slide-in-from-bottom-1 duration-300">
        {/* Hero: the promise on the left, the cartoon crew on the right */}
        <section className="mx-auto grid max-w-6xl items-center gap-6 px-6 pb-4 pt-8 lg:grid-cols-[1.05fr_1fr] lg:pt-12">
          <div className="text-center lg:text-left">
            <span className="inline-flex -rotate-2 items-center gap-1.5 rounded-full border-2 border-foreground bg-accent-3 px-3 py-1 text-xs font-bold text-foreground shadow-[3px_3px_0_hsl(var(--foreground))]">
              <Sparkles size={13} /> Made for YouTube Shorts and Facebook Reels
            </span>
            <h1 className="mt-5 font-display text-4xl font-extrabold leading-[1.05] tracking-tight text-foreground md:text-6xl">
              Turn any{" "}
              <span className="relative inline-block text-primary">
                idea
                <svg viewBox="0 0 120 14" className="absolute -bottom-2 left-0 h-3 w-full" aria-hidden="true">
                  <path d="M3 9 Q 30 2 60 8 T 117 6" fill="none" stroke="hsl(var(--accent-3))" strokeWidth="5" strokeLinecap="round" />
                </svg>
              </span>{" "}
              into a video people actually watch
            </h1>
            <p className="mx-auto mt-5 max-w-lg text-base text-muted-foreground lg:mx-0">
              Type a topic or paste a news link. Clipify writes the script, records the voice, finds the footage, adds captions and posts it for you.
            </p>
            <div className="mt-7 flex flex-wrap items-center justify-center gap-3 lg:justify-start">
              <button
                onClick={handleGoogleSignIn}
                className="inline-flex items-center gap-2 rounded-full border-2 border-foreground bg-primary px-6 py-3 text-sm font-bold text-primary-foreground shadow-[4px_4px_0_hsl(var(--foreground))] transition-all hover:-translate-y-0.5 hover:shadow-[6px_6px_0_hsl(var(--foreground))] active:translate-y-0 active:shadow-[2px_2px_0_hsl(var(--foreground))]"
              >
                Start creating, it's free <ArrowRight size={16} />
              </button>
              <span className="text-xs text-muted-foreground">Sign in with your Google account</span>
            </div>
            {params?.has("expired") && (
              <p role="status" className="mx-auto mt-4 max-w-sm rounded-lg border border-border bg-card px-3 py-2 text-xs text-foreground lg:mx-0">
                Your sign-in ran out (it lasts 24 hours). Sign in again to carry on; your projects are saved.
              </p>
            )}
            {params?.has("full") && (
              <p role="status" className="mx-auto mt-4 max-w-sm rounded-lg border border-border bg-card px-3 py-2 text-xs text-foreground lg:mx-0">
                Clipify is in a limited beta and every place is taken right now. Existing users can still sign in; new sign-ups open when places free up.
              </p>
            )}
            <div className="mt-7 flex flex-wrap justify-center gap-2 lg:justify-start">
              {STICKERS.map((t, i) => (
                <span key={t} className={`rounded-full border-2 border-foreground/80 bg-card px-3 py-1 text-xs font-semibold ${i % 2 ? "rotate-2" : "-rotate-1"}`}>{t}</span>
              ))}
            </div>
          </div>
          <LandingArt className="mx-auto w-full max-w-[520px]" />
        </section>

        {/* How it works: the real pipeline, one coloured card per step */}
        <Wave className="block h-10 w-full md:h-16" fill="hsl(var(--card))" />
        <section className="bg-card px-6 pb-14 pt-4">
          <div className="mx-auto max-w-6xl">
            <h2 className="text-center font-display text-3xl font-extrabold tracking-tight md:text-4xl">From idea to posted in six steps</h2>
            <p className="mx-auto mt-2 max-w-md text-center text-sm text-muted-foreground">You check each step and change anything you like. Clipify does the heavy lifting.</p>
            <div className="mt-10 grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
              {PIPELINE_STEPS.map(({ icon: Icon, title, desc }, i) => (
                <div key={title}
                  className={`group relative rounded-2xl border-2 border-foreground p-5 shadow-[4px_4px_0_hsl(var(--foreground))] transition-transform hover:-translate-y-1 ${TINTS[i % TINTS.length]}`}>
                  <span className="absolute -top-3 right-4 rounded-full border-2 border-foreground bg-card px-2.5 py-0.5 text-xs font-extrabold">Step {i + 1}</span>
                  <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl border-2 border-foreground bg-card text-primary transition-transform group-hover:-rotate-6">
                    <Icon size={20} />
                  </div>
                  <h3 className="mb-1 text-base font-bold">{title}</h3>
                  <p className="text-sm leading-relaxed text-foreground/75">{desc}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Closing call to action on navy */}
        <Wave className="-mb-px block h-10 w-full bg-card md:h-16" fill="hsl(var(--primary))" />
        <section className="relative overflow-hidden bg-primary px-6 py-14 text-center text-primary-foreground">
          <svg viewBox="0 0 40 40" className="cartoon-twinkle absolute left-[8%] top-8 h-8 w-8" aria-hidden="true"><path d="M20 2 Q24 16 38 20 Q24 24 20 38 Q16 24 2 20 Q16 16 20 2Z" fill="hsl(var(--accent-3))" /></svg>
          <svg viewBox="0 0 40 40" className="cartoon-twinkle absolute bottom-10 right-[10%] h-10 w-10" style={{ animationDelay: "1s" }} aria-hidden="true"><path d="M20 2 Q24 16 38 20 Q24 24 20 38 Q16 24 2 20 Q16 16 20 2Z" fill="#fff" /></svg>
          <h2 className="font-display text-3xl font-extrabold tracking-tight md:text-4xl">Your first video is a few minutes away</h2>
          <p className="mx-auto mt-2 max-w-md text-sm opacity-85">Connect YouTube or a Facebook Page once, then post to either or both from one place.</p>
          <button
            onClick={handleGoogleSignIn}
            className="mt-6 inline-flex items-center gap-2 rounded-full border-2 border-white bg-accent-3 px-6 py-3 text-sm font-bold text-foreground shadow-[4px_4px_0_rgba(255,255,255,0.9)] transition-all hover:-translate-y-0.5"
          >
            Make my first video <ArrowRight size={16} />
          </button>
          <footer className="mt-12 flex items-center justify-center gap-4 text-xs opacity-80">
            <span>© 2026 CLIPIFY</span>
            <a href="/privacy" className="underline hover:opacity-100">Privacy</a>
            <a href="/terms" className="underline hover:opacity-100">Terms</a>
          </footer>
        </section>
      </div>
    </div>
  );
};

export default Login;
