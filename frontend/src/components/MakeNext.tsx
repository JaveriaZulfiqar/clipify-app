import { useNavigate } from "react-router-dom";
import { Sparkles } from "lucide-react";
import { startNextVideo } from "@/lib/reuse";

export function MakeNext({ label, topic, notes, platform }: { label: string; topic: string; notes: string; platform: string }) {
  const navigate = useNavigate();
  return (
    <button type="button" title="Start a new video with this filled in (you can change it)"
      onClick={() => { startNextVideo({ topic, notes, platform }); navigate("/input"); }}
      className="inline-flex shrink-0 items-center gap-1 text-[11px] font-medium text-primary hover:underline">
      <Sparkles size={11} /> {label}
    </button>
  );
}
