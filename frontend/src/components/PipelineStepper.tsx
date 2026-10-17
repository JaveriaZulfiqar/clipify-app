import { Link } from "react-router-dom";
import { FileText, Sparkles, Mic, Film, Crop, Send, ArrowLeft } from "lucide-react";
import { cn } from "@/lib/utils";

export type PipelineStage = "input" | "script" | "voice" | "video" | "export" | "publish";

const STEPS: { key: PipelineStage; label: string; to: string; icon: typeof FileText }[] = [
  { key: "input",   label: "Content",  to: "/input",   icon: FileText  },
  { key: "script",  label: "Script",   to: "/script",  icon: Sparkles  },
  { key: "voice",   label: "Voice",    to: "/voice",   icon: Mic       },
  { key: "video",   label: "Video",    to: "/video",   icon: Film      },
  { key: "export",  label: "Export",   to: "/export",  icon: Crop      },
  { key: "publish", label: "Publish",  to: "/publish", icon: Send      },
];

// Compact wayfinding row shown in PageHeader on the six pipeline pages so the
// user always knows where they are in the create → publish flow and can jump
// stages directly, instead of the flat, undifferentiated sidebar list being
// the only orientation cue. Every pipeline page already restores its own
// generated content on mount (Script/Voice/Video's own effects re-fetch the
// latest artifact for the current project), so jumping back here always
// lands on real, already-generated content rather than a blank form.
export function PipelineStepper({ current }: { current: PipelineStage }) {
  const currentIndex = STEPS.findIndex((s) => s.key === current);
  const previous = currentIndex > 0 ? STEPS[currentIndex - 1] : null;

  return (
    <nav aria-label="Pipeline stage" className="flex items-center gap-3 overflow-x-auto">
      {previous && (
        <Link
          to={previous.to}
          title={`Back to ${previous.label}`}
          className="flex shrink-0 items-center gap-1 rounded-full border border-border px-2.5 py-1 text-xs font-medium text-foreground/80 transition-colors hover:border-primary/40 hover:text-primary"
        >
          <ArrowLeft size={12} /> Back
        </Link>
      )}
      {STEPS.map((step, i) => {
        const isCurrent = step.key === current;
        const isPast = i < currentIndex;
        const Icon = step.icon;
        return (
          <div key={step.key} className="flex shrink-0 items-center">
            {i > 0 && (
              <div className={cn("h-px w-4 shrink-0", isPast || isCurrent ? "bg-primary/40" : "bg-border")} />
            )}
            <Link
              to={step.to}
              title={step.label}
              className={cn(
                "flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium transition-colors",
                isCurrent
                  ? "bg-primary/10 text-primary"
                  : isPast
                  ? "text-foreground/70 hover:text-primary"
                  : "text-muted-foreground/60 hover:text-foreground",
              )}
            >
              <Icon size={12} />
              <span className="hidden xl:inline">{step.label}</span>
            </Link>
          </div>
        );
      })}
    </nav>
  );
}
