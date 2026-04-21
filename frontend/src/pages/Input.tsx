import { useState } from "react";
import { Link } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";

const Input = () => {
  const [topic, setTopic] = useState("");
  const [url, setUrl] = useState("");
  const [platform, setPlatform] = useState("YouTube Shorts");
  const [tone, setTone] = useState("Formal");
  const [speed, setSpeed] = useState("1x");

  const inputClass =
    "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary";
  const labelClass = "text-sm font-medium text-foreground mb-2 block";
  const cardClass = "rounded-xl border border-border bg-card p-6";

  return (
    <DashboardLayout>
      <div className="mx-auto max-w-7xl px-6 py-8">
        <h1 className="text-2xl font-semibold tracking-tight">Multimedia Input Ingestion</h1>
        <p className="text-sm text-muted-foreground mt-1">Provide a source for your short-form video.</p>

        <div className="mt-8 grid grid-cols-1 gap-6 md:grid-cols-2">
          {/* Section 1 — Text Input */}
          <div className={cardClass}>
            <h2 className="text-base font-semibold text-foreground mb-4">Enter Your Topic</h2>
            <label className={labelClass}>Video Topic or Script</label>
            <textarea
              rows={4}
              className={inputClass}
              placeholder="Describe your video idea or paste your script topic here..."
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
            />
          </div>

          {/* Section 2 — URL Input */}
          <div className={cardClass}>
            <h2 className="text-base font-semibold text-foreground mb-4">Import from URL</h2>
            <label className={labelClass}>Article or Blog URL</label>
            <input
              type="text"
              className={inputClass}
              placeholder="https://yourblog.com/article"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
            />
            <p className="text-xs text-muted-foreground mt-2 mb-4">We will extract the content automatically</p>
            <button
              onClick={() => console.log("Fetch URL:", url)}
              className="flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:bg-primary/90 transition-colors"
            >
              <Link size={15} />
              Fetch Content
            </button>
          </div>
        </div>

        {/* Settings Card */}
        <div className={`${cardClass} mt-6`}>
          <h2 className="text-base font-semibold text-foreground mb-4">Production Settings</h2>
          <div className="grid grid-cols-1 gap-6 sm:grid-cols-3">
            <div>
              <label className={labelClass}>Platform</label>
              <select className={inputClass} value={platform} onChange={(e) => setPlatform(e.target.value)}>
                <option>YouTube Shorts</option>
                <option>Facebook Reels</option>
              </select>
            </div>
            <div>
              <label className={labelClass}>Tone</label>
              <select className={inputClass} value={tone} onChange={(e) => setTone(e.target.value)}>
                <option>Formal</option>
                <option>Casual</option>
                <option>Energetic</option>
              </select>
            </div>
            <div>
              <label className={labelClass}>Speed</label>
              <select className={inputClass} value={speed} onChange={(e) => setSpeed(e.target.value)}>
                <option>0.75x</option>
                <option>1x</option>
                <option>1.25x</option>
                <option>1.5x</option>
              </select>
            </div>
          </div>
        </div>

        {/* Action Row */}
        <div className="mt-6">
          <button
            onClick={() => console.log({ topic, url, platform, tone, speed })}
            className="w-full rounded-lg bg-primary px-4 py-3 text-sm font-semibold text-primary-foreground hover:bg-primary/90 transition-colors"
          >
            Generate Script →
          </button>
          <p className="text-xs text-muted-foreground mt-2 text-center">
            Your content will be processed and sent to the Script Engine
          </p>
        </div>
      </div>
    </DashboardLayout>
  );
};

export default Input;
