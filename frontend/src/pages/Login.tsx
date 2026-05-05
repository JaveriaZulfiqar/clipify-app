import { Sparkles, Zap, FileText, Mic, Mic2, Video, Globe, Music, Download, BarChart3, Play, ChevronRight, LogIn } from "lucide-react";

const handleGoogleSignIn = () => {
  window.location.href = "http://localhost:8000/auth/login";
};

const Login = () => {
  return (
    <div className="relative overflow-hidden bg-background">

      {/* SECTION 1 — NAVBAR */}
      <header className="fixed top-0 left-0 right-0 z-50 border-b border-border/50 bg-background/80 backdrop-blur-md">
        <div className="h-16 flex items-center justify-between px-6 max-w-7xl mx-auto">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary">
              <Sparkles className="h-4 w-4 text-primary-foreground" />
            </div>
            <span className="text-lg font-semibold tracking-tight">CLIPIFY</span>
          </div>
          <div className="flex items-center gap-3">
            <button onClick={handleGoogleSignIn} className="rounded-lg border border-border bg-transparent px-4 py-2 text-sm font-medium text-foreground hover:bg-secondary transition-colors">
              Sign In
            </button>
            <button onClick={handleGoogleSignIn} className="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 transition-colors">
              Get Started Free
            </button>
          </div>
        </div>
      </header>

      {/* SECTION 2 — HERO */}
      <section className="relative min-h-screen flex flex-col items-center justify-center text-center px-6 pt-16">
        {/* Background orbs */}
        <div className="absolute top-20 left-1/2 -translate-x-1/2 w-[600px] h-[600px] bg-primary/5 rounded-full blur-3xl pointer-events-none" />
        <div className="absolute top-40 left-20 w-32 h-32 bg-primary/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute top-60 right-20 w-24 h-24 bg-emerald-400/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative flex flex-col items-center">
          {/* Badge */}
          <span className="inline-flex items-center gap-2 rounded-full border border-primary/30 bg-primary/10 px-4 py-1.5 text-xs text-primary mb-6">
            <Zap size={12} /> AI-Powered Video Creation Platform
          </span>

          {/* Heading */}
          <h1 className="text-5xl md:text-7xl font-bold tracking-tight">
            Create Viral Short-Form
          </h1>
          <h1 className="text-5xl md:text-7xl font-bold tracking-tight bg-gradient-to-r from-primary via-emerald-400 to-primary bg-clip-text text-transparent">
            Videos with AI
          </h1>

          {/* Subtitle */}
          <p className="text-lg text-muted-foreground max-w-2xl mx-auto mt-6 leading-relaxed">
            Transform any idea or blog URL into a professional short-form video in minutes. AI writes the script, generates the voiceover, and produces the reel — you just approve.
          </p>

          {/* CTA buttons */}
          <div className="flex flex-wrap items-center justify-center gap-4 mt-10">
            <button onClick={handleGoogleSignIn} className="rounded-xl bg-primary px-8 py-4 text-base font-semibold text-primary-foreground hover:bg-primary/90 shadow-lg shadow-primary/25 transition-all hover:scale-105">
              Start Creating for Free →
            </button>
            <button className="flex items-center gap-2 rounded-xl border border-border bg-card px-8 py-4 text-base font-medium text-foreground hover:bg-secondary transition-colors">
              <Play size={16} /> Watch Demo
            </button>
          </div>
          <p className="text-xs text-muted-foreground mt-4">No credit card required · Free to get started · Cancel anytime</p>

          {/* Stats */}
          <div className="flex items-center gap-8 mt-16 flex-wrap justify-center">
            {[
              { num: "10x Faster", label: "Content Creation" },
              { num: "6 AI Voices", label: "Natural Sounding" },
              { num: "2 Platforms", label: "YouTube & Facebook" },
            ].map(({ num, label }, i) => (
              <div key={num} className="flex items-center gap-8">
                <div className="text-center">
                  <p className="text-2xl font-bold text-primary">{num}</p>
                  <p className="text-xs text-muted-foreground">{label}</p>
                </div>
                {i < 2 && <div className="h-8 w-px bg-border" />}
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* SECTION 3 — HOW IT WORKS */}
      <section className="py-24 px-6">
        <div className="max-w-7xl mx-auto">
          <div className="flex flex-col items-center mb-16">
            <span className="inline-flex items-center gap-2 rounded-full border border-primary/30 bg-primary/10 px-4 py-1.5 text-xs text-primary mb-4">
              <Zap size={12} /> Simple 4-Step Process
            </span>
            <h2 className="text-3xl md:text-4xl font-bold text-center mt-3">From idea to published reel in minutes</h2>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
            {[
              { num: "01", icon: FileText, title: "Input Your Idea",     desc: "Type your topic or paste any blog URL. Our AI extracts and structures the content automatically." },
              { num: "02", icon: Sparkles, title: "AI Writes Script",    desc: "Choose your style — storytelling, listicle, or news. Get 2-3 hook variations to pick from." },
              { num: "03", icon: Mic,      title: "Voice Generation",    desc: "Select from 6 neural AI voices. Adjust tone, speed, and pitch. Add background music." },
              { num: "04", icon: Video,    title: "Publish Everywhere",  desc: "Export as MP3 or WAV. Publish directly to YouTube Shorts and Facebook Reels." },
            ].map(({ num, icon: Icon, title, desc }, i) => (
              <div key={num} className="flex items-start gap-2">
                <div className="relative rounded-2xl border border-border bg-card p-6 flex-1">
                  <div className="absolute -top-3 -left-3 w-8 h-8 rounded-full bg-primary text-primary-foreground text-sm font-bold flex items-center justify-center">
                    {num}
                  </div>
                  <Icon size={24} className="text-primary mb-4 mt-2" />
                  <h3 className="text-sm font-semibold text-foreground mb-2">{title}</h3>
                  <p className="text-xs text-muted-foreground leading-relaxed">{desc}</p>
                </div>
                {i < 3 && (
                  <div className="hidden lg:flex items-center justify-center text-primary opacity-30 mt-16 shrink-0">
                    <ChevronRight size={24} />
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* SECTION 4 — FEATURES GRID */}
      <section className="py-24 px-6 bg-card/30">
        <h2 className="text-3xl md:text-4xl font-bold text-center mb-4">Everything you need to go viral</h2>
        <p className="text-muted-foreground text-center mb-16">One platform, complete workflow</p>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 max-w-7xl mx-auto">
          {[
            { icon: Globe,     title: "URL Content Extraction",   desc: "Paste any blog or article URL. We scrape, clean and structure the content for AI processing." },
            { icon: Zap,       title: "Instant Script Generation", desc: "Gemini AI writes platform-optimized scripts with multiple hook variations in seconds." },
            { icon: Mic2,      title: "6 Neural AI Voices",        desc: "Male and female voices across formal, casual and energetic tones using Microsoft Edge TTS." },
            { icon: Music,     title: "Background Music",          desc: "4 music styles — ambient, upbeat, cinematic, lo-fi. Mix at custom volume levels." },
            { icon: Download,  title: "MP3 & WAV Export",          desc: "Professional quality audio at 192kbps MP3 or uncompressed WAV format." },
            { icon: BarChart3, title: "Analytics Dashboard",       desc: "Track performance across YouTube and Facebook. See what content works best." },
          ].map(({ icon: Icon, title, desc }) => (
            <div key={title} className="rounded-2xl border border-border bg-card p-6 hover:border-primary/30 transition-colors group">
              <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center text-primary mb-4 group-hover:bg-primary/20 transition-colors">
                <Icon size={18} />
              </div>
              <h3 className="text-sm font-semibold text-foreground mb-2">{title}</h3>
              <p className="text-xs text-muted-foreground leading-relaxed">{desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* SECTION 5 — SAMPLE REELS */}
      <section className="py-24 px-6">
        <h2 className="text-3xl font-bold text-center mb-4">See what creators are making</h2>
        <p className="text-muted-foreground text-center mb-12">Real projects built with CLIPIFY</p>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 max-w-5xl mx-auto">
          {[
            { title: "Top 5 AI Tools for Students",        duration: "2:34", meta: "124K views · 2h ago",  platform: "YouTube Shorts",  grad: "from-emerald-900 to-emerald-600" },
            { title: "How to Start a Business in 2026",    duration: "1:45", meta: "89K views · 5h ago",   platform: "Facebook Reels",  grad: "from-green-900 to-teal-600"     },
            { title: "Morning Routine That Changed My Life", duration: "3:12", meta: "201K views · 1d ago", platform: "YouTube Shorts",  grad: "from-green-800 to-emerald-500"  },
          ].map(({ title, duration, meta, platform, grad }) => (
            <div key={title} className="rounded-2xl border border-border bg-card overflow-hidden group hover:border-primary/30 transition-colors">
              <div className={`relative h-48 bg-gradient-to-br ${grad} flex items-center justify-center`}>
                <div className="w-12 h-12 rounded-full bg-white/20 flex items-center justify-center">
                  <Play size={20} className="text-white" />
                </div>
                <span className="absolute top-3 right-3 rounded-md bg-black/50 px-2 py-0.5 text-xs text-white">{duration}</span>
              </div>
              <div className="p-4">
                <p className="text-sm font-semibold">{title}</p>
                <p className="text-xs text-muted-foreground mt-1">{meta}</p>
                <span className="inline-block mt-2 rounded-full border border-border px-2 py-0.5 text-xs text-muted-foreground">{platform}</span>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* SECTION 6 — CTA BANNER */}
      <section className="py-24 px-6 text-center">
        <div className="relative max-w-4xl mx-auto rounded-3xl bg-gradient-to-br from-primary/20 via-emerald-900/20 to-primary/10 border border-primary/20 p-16 overflow-hidden">
          <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
            <div className="w-96 h-96 bg-primary/10 rounded-full blur-3xl" />
          </div>
          <div className="relative">
            <h2 className="text-3xl md:text-4xl font-bold mb-4">Ready to create your first viral reel?</h2>
            <p className="text-muted-foreground mb-8">Join thousands of creators using CLIPIFY to grow their audience</p>
            <button onClick={handleGoogleSignIn} className="rounded-xl bg-primary px-10 py-4 text-base font-semibold text-primary-foreground hover:bg-primary/90 shadow-lg shadow-primary/25 transition-all hover:scale-105">
              Get Started Free — It's Free
            </button>
            <p className="text-xs text-muted-foreground mt-4">No credit card required</p>
          </div>
        </div>
      </section>

      {/* SECTION 7 — FOOTER */}
      <footer className="border-t border-border py-8 px-6">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-2">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-primary">
              <Sparkles className="h-3.5 w-3.5 text-primary-foreground" />
            </div>
            <span className="text-sm font-semibold">CLIPIFY</span>
            <span className="text-xs text-muted-foreground ml-2">© 2026 CLIPIFY. All rights reserved.</span>
          </div>
          <div className="flex items-center gap-6">
            {["Privacy Policy", "Terms of Service", "Contact"].map((t) => (
              <a key={t} href="#" className="text-xs text-muted-foreground hover:text-foreground transition-colors">{t}</a>
            ))}
          </div>
        </div>
      </footer>

    </div>
  );
};

export default Login;
