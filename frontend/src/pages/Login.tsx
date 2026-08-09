import { Sparkles, Mic, FileText, Play, ChevronDown, ArrowRight, Check } from "lucide-react";
import { apiUrl } from "@/lib/apiClient";

const handleGoogleSignIn = () => {
  window.location.href = apiUrl("/auth/login");
};

const Login = () => {
  return (
    <div className="relative bg-background overflow-x-hidden">

      {/* NAVBAR */}
      <header className="fixed top-0 inset-x-0 z-50 h-16 border-b border-border/30 bg-background/70 backdrop-blur-xl">
        <div className="h-full flex items-center justify-between px-6 max-w-7xl mx-auto">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary">
              <Sparkles className="h-4 w-4 text-primary-foreground" />
            </div>
            <span className="text-lg font-semibold tracking-tight">CLIPIFY</span>
            <span className="rounded-full bg-primary/10 text-primary text-xs px-2 py-0.5 ml-1">beta</span>
          </div>
          <nav className="hidden md:flex items-center gap-8">
            {["Features", "How it Works", "Voices", "Pricing"].map((t) => (
              <a key={t} href="#" className="text-sm text-muted-foreground hover:text-foreground transition-colors">{t}</a>
            ))}
          </nav>
          <div className="flex items-center gap-3">
            <button onClick={handleGoogleSignIn} className="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 transition-colors">
              Get Started
            </button>
          </div>
        </div>
      </header>

      {/* HERO */}
      <section className="relative min-h-screen flex flex-col items-center justify-center text-center px-6 pt-16">
        {/* Background layers */}
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_center,_var(--tw-gradient-stops))] from-primary/10 via-background to-background pointer-events-none" />
        <div className="absolute inset-0 bg-[linear-gradient(rgba(34,197,94,0.03)_1px,transparent_1px),linear-gradient(90deg,rgba(34,197,94,0.03)_1px,transparent_1px)] bg-[size:64px_64px] pointer-events-none" />
        <div className="absolute top-32 left-16 w-48 h-48 bg-primary/8 rounded-full blur-3xl pointer-events-none" />
        <div className="absolute top-48 right-24 w-32 h-32 bg-emerald-400/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute bottom-32 left-1/3 w-64 h-64 bg-primary/5 rounded-full blur-3xl pointer-events-none" />

        {/* Floating crystals */}
        <div className="absolute top-32 left-16 w-3 h-3 rounded-full bg-primary/40 animate-pulse" style={{animationDelay: '0s'}} />
        <div className="absolute top-48 left-32 w-1.5 h-1.5 rounded-full bg-primary/30 animate-pulse" style={{animationDelay: '0.5s'}} />
        <div className="absolute top-24 right-24 w-2 h-2 rounded-full bg-primary/50 animate-pulse" style={{animationDelay: '1s'}} />
        <div className="absolute top-64 right-16 w-1 h-1 rounded-full bg-primary/40 animate-pulse" style={{animationDelay: '1.5s'}} />
        <div className="absolute bottom-48 left-24 w-2.5 h-2.5 rounded-full bg-primary/30 animate-pulse" style={{animationDelay: '0.75s'}} />
        <div className="absolute bottom-32 right-32 w-1.5 h-1.5 rounded-full bg-primary/50 animate-pulse" style={{animationDelay: '0.25s'}} />
        {/* Small diamond shapes */}
        <div className="absolute top-40 left-1/4 w-2 h-2 bg-primary/20 rotate-45 animate-pulse" style={{animationDelay: '1.2s'}} />
        <div className="absolute top-72 right-1/4 w-1.5 h-1.5 bg-primary/25 rotate-45 animate-pulse" style={{animationDelay: '0.8s'}} />
        <div className="absolute bottom-40 left-1/3 w-2 h-2 bg-primary/15 rotate-45 animate-pulse" style={{animationDelay: '1.8s'}} />

        <div className="relative flex flex-col items-center max-w-5xl mx-auto">
          {/* Announcement banner */}
          <button onClick={handleGoogleSignIn} className="inline-flex items-center gap-2 rounded-full border border-primary/20 bg-primary/5 px-4 py-2 text-sm mb-8 hover:bg-primary/10 transition-colors">
            <Sparkles size={14} className="text-primary" />
            <span className="text-muted-foreground">Introducing AI-Powered Video Creation</span>
            <ArrowRight size={12} className="text-primary" />
          </button>

          {/* Headline */}
          <h1 className="text-6xl md:text-8xl font-black tracking-tight leading-none">
            Turn Any Idea Into
          </h1>
          <h1 className="text-6xl md:text-8xl font-black tracking-tight leading-none bg-gradient-to-r from-primary via-emerald-300 to-primary bg-clip-text text-transparent mt-2">
            A Viral Reel
          </h1>
          <h1 className="text-6xl md:text-8xl font-black tracking-tight leading-none text-foreground/20 mt-2">
            In Minutes.
          </h1>

          {/* Subtitle */}
          <p className="text-xl text-muted-foreground max-w-xl mx-auto mt-8 leading-relaxed">
            No editing skills. No expensive tools. Just your idea — and our AI does the rest.
          </p>

          {/* CTA */}
          <div className="flex flex-col sm:flex-row items-center gap-4 mt-10">
            <button
              onClick={handleGoogleSignIn}
              className="flex items-center gap-2 rounded-xl bg-gradient-to-r from-primary to-emerald-400 px-8 py-4 text-base font-semibold text-primary-foreground shadow-lg shadow-primary/25 hover:scale-105 transition-transform"
            >
              Start Creating Free <ArrowRight size={18} />
            </button>
          </div>

          {/* Social proof */}
          <div className="flex flex-wrap items-center justify-center gap-6 mt-8 text-xs text-muted-foreground">
            {["✓ Free to start", "✓ No credit card", "✓ Cancel anytime"].map((t) => (
              <span key={t}>{t}</span>
            ))}
          </div>
        </div>

        {/* Scroll indicator */}
        <div className="absolute bottom-8 left-1/2 -translate-x-1/2 animate-bounce text-muted-foreground/40">
          <ChevronDown size={24} />
        </div>
      </section>

      {/* FEATURES SECTION */}
      <section className="relative py-32 px-6 max-w-7xl mx-auto">
        <div className="absolute top-20 right-10 w-1 h-1 rounded-full bg-primary/60 animate-pulse" style={{animationDelay: '0.3s'}} />
        <div className="absolute top-1/3 left-8 w-2 h-2 bg-primary/20 rotate-45 animate-pulse" style={{animationDelay: '1.1s'}} />
        <div className="absolute bottom-20 left-1/4 w-1.5 h-1.5 rounded-full bg-emerald-400/30 animate-pulse" style={{animationDelay: '0.6s'}} />
        <p className="text-xs font-semibold tracking-widest text-primary uppercase mb-4 text-center">WHAT WE DO</p>
        <h2 className="text-4xl md:text-5xl font-bold text-center mb-2">Everything you need,</h2>
        <h2 className="text-4xl md:text-5xl font-bold text-center text-foreground/30 mb-20">nothing you don't.</h2>

        {/* Row 1 */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-16 items-center mb-24">
          <div>
            <p className="text-8xl font-black text-primary/10 leading-none mb-4">01</p>
            <h3 className="text-2xl font-bold mb-4">Drop your idea. We handle the rest.</h3>
            <p className="text-muted-foreground leading-relaxed mb-6">
              Type a topic, paste a URL, or describe your vision. Our AI extracts, structures and prepares your content for the pipeline.
            </p>
            <div className="space-y-2">
              {["URL content extraction", "Auto content cleaning", "Platform targeting"].map((f) => (
                <div key={f} className="flex items-center gap-2 text-sm text-muted-foreground">
                  <Check size={14} className="text-primary shrink-0" /> {f}
                </div>
              ))}
            </div>
          </div>
          <div className="rounded-2xl border border-border bg-card p-6 space-y-3">
            <div className="rounded-lg border border-border bg-background p-3 text-xs text-muted-foreground">https://yourblog.com/article-about-ai-tools</div>
            <div className="flex gap-2">
              <div className="flex-1 rounded-lg border border-primary/30 bg-primary/5 p-3 text-xs text-primary">✓ Content extracted — 2,847 chars</div>
            </div>
            <div className="grid grid-cols-3 gap-2">
              {["YouTube Shorts", "Casual", "60s"].map((v) => (
                <div key={v} className="rounded-md border border-border bg-secondary px-2 py-1.5 text-xs text-center text-muted-foreground">{v}</div>
              ))}
            </div>
            <div className="rounded-lg bg-gradient-to-r from-primary to-emerald-400 p-3 text-xs font-semibold text-primary-foreground text-center">
              Process Content & Generate Script →
            </div>
          </div>
        </div>

        {/* Row 2 */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-16 items-center">
          <div className="rounded-2xl border border-border bg-card p-6 space-y-3 order-2 lg:order-1">
            <div className="rounded-lg border border-border bg-background p-3 text-xs text-muted-foreground leading-relaxed">
              "Did you know that 73% of people learn better with visual content? Today I'm breaking down the top 5 AI tools that are changing how students study..."
            </div>
            <div className="grid grid-cols-3 gap-2">
              {["Hook 1", "Hook 2", "Hook 3"].map((h, i) => (
                <div key={h} className={`rounded-lg border p-2 text-xs text-center ${i === 0 ? "border-primary bg-primary/5 text-primary" : "border-border text-muted-foreground"}`}>{h}</div>
              ))}
            </div>
            <div className="flex gap-2 text-xs text-muted-foreground">
              <span className="rounded-md border border-border bg-secondary px-2 py-1">142 words</span>
              <span className="rounded-md border border-border bg-secondary px-2 py-1">~1m 26s</span>
              <span className="rounded-md border border-border bg-secondary px-2 py-1">storytelling</span>
            </div>
          </div>
          <div className="order-1 lg:order-2">
            <p className="text-8xl font-black text-primary/10 leading-none mb-4">02</p>
            <h3 className="text-2xl font-bold mb-4">Scripts that actually convert.</h3>
            <p className="text-muted-foreground leading-relaxed mb-6">
              Llama 3.3 70B writes platform-optimized scripts in 6 styles. Get 3 hook variations and pick the one that fits.
            </p>
            <div className="space-y-2">
              {["6 script styles", "3 hook variations", "Tone customization"].map((f) => (
                <div key={f} className="flex items-center gap-2 text-sm text-muted-foreground">
                  <Check size={14} className="text-primary shrink-0" /> {f}
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* VISION SECTION */}
      <section className="py-32 px-6 relative overflow-hidden">
        <div className="absolute inset-0 bg-gradient-to-br from-primary/5 via-transparent to-emerald-900/10 pointer-events-none" />
        <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[600px] h-[600px] bg-primary/5 rounded-full blur-3xl pointer-events-none" />
        <div className="absolute top-16 left-20 w-2 h-2 bg-primary/30 rotate-45 animate-pulse" />
        <div className="absolute bottom-20 right-24 w-3 h-3 rounded-full bg-emerald-400/20 animate-pulse" style={{animationDelay: '1s'}} />
        <div className="relative max-w-4xl mx-auto text-center">
          <p className="text-xs font-semibold tracking-widest text-primary uppercase mb-6">OUR VISION</p>
          <div className="text-6xl text-primary/20 font-serif leading-none mb-4">&ldquo;</div>
          <h2 className="text-3xl md:text-4xl font-bold leading-relaxed mb-6">
            We believe every creator deserves a{" "}
            <span className="bg-gradient-to-r from-primary to-emerald-300 bg-clip-text text-transparent">
              professional studio
            </span>{" "}
            — not just those with big budgets.
          </h2>
          <p className="text-lg text-muted-foreground leading-relaxed max-w-2xl mx-auto mb-12">
            CLIPIFY was built for the solo creator grinding at midnight, the small business owner with big ideas,
            and the educator who wants to reach more students. We took everything that made video creation hard —
            scripting, voiceovers, editing — and handed it to AI. You focus on your message. We handle the rest.
          </p>
          <div className="flex flex-wrap items-center justify-center gap-4">
            {[
              { emoji: "🎯", text: "Built for creators, not corporations" },
              { emoji: "⚡", text: "Fast enough to keep up with trends" },
              { emoji: "🤝", text: "AI as your creative partner" },
            ].map(({ emoji, text }) => (
              <div key={text} className="flex items-center gap-2 rounded-full border border-border bg-card px-5 py-2.5 text-sm text-muted-foreground hover:border-primary/30 hover:text-foreground transition-colors">
                <span>{emoji}</span>
                <span>{text}</span>
              </div>
            ))}
          </div>
          <div className="mt-16 rounded-2xl border border-border bg-card/50 p-8 text-left max-w-2xl mx-auto">
            <p className="text-sm text-muted-foreground italic leading-relaxed mb-4">
              &ldquo;We started CLIPIFY because we were tired of spending hours on a 60-second video.
              There had to be a better way. This is it.&rdquo;
            </p>
            <div className="flex items-center gap-3">
              <div className="w-8 h-8 rounded-full bg-gradient-to-br from-primary to-emerald-400 flex items-center justify-center text-xs font-bold text-primary-foreground">J</div>
              <div>
                <p className="text-sm font-medium">Javeria Zulfiqar</p>
                <p className="text-xs text-muted-foreground">Co-founder, CLIPIFY</p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* VOICES SECTION */}
      <section className="py-24 px-6 bg-card/20">
        <h2 className="text-3xl md:text-4xl font-bold text-center mb-3">6 voices. One perfect fit.</h2>
        <p className="text-muted-foreground text-center mb-12">Male and female neural voices across every tone</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 max-w-5xl mx-auto">
          {[
            { init: "G",  name: "Guy",      desc: "Deep & Authoritative",    gender: "Male",   tone: "Formal"    },
            { init: "A",  name: "Aria",     desc: "Clear & Professional",    gender: "Female", tone: "Formal"    },
            { init: "An", name: "Andrew",   desc: "Warm & Conversational",   gender: "Male",   tone: "Casual"    },
            { init: "J",  name: "Jenny",    desc: "Friendly & Approachable", gender: "Female", tone: "Casual"    },
            { init: "E",  name: "Eric",     desc: "Bold & Dynamic",          gender: "Male",   tone: "Energetic" },
            { init: "M",  name: "Michelle", desc: "Vibrant & Energetic",     gender: "Female", tone: "Energetic" },
          ].map(({ init, name, desc, gender, tone }) => (
            <div key={name} className="rounded-2xl border border-border bg-card p-5 hover:border-primary/30 transition-colors">
              <div className="w-12 h-12 rounded-full bg-primary/10 flex items-center justify-center text-xl font-bold text-primary mb-3">
                {init}
              </div>
              <p className="text-base font-semibold">{name}</p>
              <p className="text-xs text-muted-foreground mt-0.5 mb-3">{desc}</p>
              <div className="flex gap-2">
                <span className="rounded-full border border-border px-2 py-0.5 text-xs text-muted-foreground">{gender}</span>
                <span className="rounded-full border border-primary/20 bg-primary/5 px-2 py-0.5 text-xs text-primary">{tone}</span>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* FINAL CTA */}
      <section className="py-32 px-6 text-center relative">
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_center,_var(--tw-gradient-stops))] from-primary/8 via-background to-background pointer-events-none" />
        <div className="relative max-w-3xl mx-auto">
          <p className="text-sm text-primary font-medium mb-4">Ready to go viral?</p>
          <h2 className="text-5xl font-black mb-2">Your first reel is</h2>
          <h2 className="text-5xl font-black bg-gradient-to-r from-primary to-emerald-300 bg-clip-text text-transparent mb-10">
            one click away.
          </h2>
          <button
            onClick={handleGoogleSignIn}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-primary to-emerald-400 px-10 py-4 text-base font-semibold text-primary-foreground shadow-lg shadow-primary/25 hover:scale-105 transition-transform"
          >
            Get Started Free <ArrowRight size={18} />
          </button>
          <div className="flex items-center justify-center gap-3 mt-8">
            <div className="flex -space-x-2">
              {["bg-emerald-500", "bg-teal-500", "bg-green-600"].map((c, i) => (
                <div key={i} className={`w-8 h-8 rounded-full ${c} border-2 border-background`} />
              ))}
            </div>
            <span className="text-sm text-muted-foreground">Join creators already using CLIPIFY</span>
          </div>
        </div>
      </section>

      {/* FOOTER */}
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
            {["Privacy", "Terms", "Contact"].map((t) => (
              <a key={t} href="#" className="text-xs text-muted-foreground hover:text-foreground transition-colors">{t}</a>
            ))}
          </div>
        </div>
      </footer>

    </div>
  );
};

export default Login;
