import { useEffect, useState } from "react";
import { Loader2, Target } from "lucide-react";
import { apiFetch } from "@/lib/apiClient";

type Bucket = "below" | "near" | "above";
interface Row {
  publish_job_id: string; title: string | null; platform: string | null; age_hours: number | null; views: number | null;
  predicted: Bucket | null; predicted_factor: number | null; actual: Bucket | null; actual_factor: number | null;
  status: "matched" | "missed" | "too_early" | "waiting_for_peers" | "no_prediction" | "no_numbers";
}
interface Result {
  rows: Row[];
  summary: { compared: number; agreed: number; usual_views: number | null; rate: number | null; needed: number; chance: number; note: string };
}

const WORD: Record<Bucket, string> = { below: "below usual", near: "about usual", above: "above usual" };
const STATUS: Record<Row["status"], { text: string; cls: string }> = {
  matched: { text: "Right", cls: "bg-emerald-500/15 text-emerald-600" },
  missed: { text: "Missed", cls: "bg-amber-500/15 text-amber-600" },
  too_early: { text: "Too early", cls: "bg-secondary text-muted-foreground" },
  waiting_for_peers: { text: "Needs more videos", cls: "bg-secondary text-muted-foreground" },
  no_prediction: { text: "No estimate", cls: "bg-secondary text-muted-foreground" },
  no_numbers: { text: "No numbers yet", cls: "bg-secondary text-muted-foreground" },
};

/** The model's estimate for each published video next to what the video really earned. Honest about being too early or too few. */
export function PredictionCheck() {
  const [data, setData] = useState<Result | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => { apiFetch<Result>("/analytics/prediction-check").then(setData).catch(() => setFailed(true)); }, []);

  if (failed) return null;
  return (
    <div className="mb-5 rounded-xl border border-border bg-card p-5">
      <div className="mb-1 flex items-center gap-2"><Target size={16} className="text-primary" /><h2 className="text-sm font-semibold">Did the prediction come true?</h2></div>
      <p className="mb-3 text-xs text-muted-foreground">
        Before you publish, Clipify estimates whether a video will land below, near or above your usual one. Here that estimate is checked against what each video really earned,
        compared with your own median video. This is how the model proves itself, or doesn't.
      </p>
      {!data ? (
        <div className="flex items-center gap-2 text-xs text-muted-foreground"><Loader2 size={13} className="animate-spin" /> Checking…</div>
      ) : data.rows.length === 0 ? (
        <p className="text-xs text-muted-foreground">Publish a video and it will appear here.</p>
      ) : (
        <>
          <p className="mb-3 rounded-lg bg-primary/5 px-3 py-2 text-xs">{data.summary.note}</p>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px] text-left text-xs">
              <thead className="text-muted-foreground"><tr>
                <th className="py-1.5 pr-3 font-medium">Video</th><th className="pr-3 font-medium">Predicted</th>
                <th className="pr-3 font-medium">Actual</th><th className="pr-3 text-right font-medium">Views</th><th className="font-medium">Result</th>
              </tr></thead>
              <tbody>
                {data.rows.map((r) => (
                  <tr key={r.publish_job_id} className="border-t border-border">
                    <td className="max-w-[220px] truncate py-2 pr-3" title={r.title ?? ""}>{r.title || "Untitled"}</td>
                    <td className="pr-3">{r.predicted ? WORD[r.predicted] : "—"}</td>
                    <td className="pr-3">{r.actual ? `${WORD[r.actual]}${r.actual_factor ? ` (${r.actual_factor}×)` : ""}` : "—"}</td>
                    <td className="pr-3 text-right tabular-nums">{r.views ?? "—"}</td>
                    <td><span className={`rounded px-1.5 py-0.5 ${STATUS[r.status].cls}`}>{STATUS[r.status].text}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
