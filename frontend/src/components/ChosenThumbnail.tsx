import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Image as ImageIcon } from "lucide-react";
import { apiFetch, apiFetchBlob } from "@/lib/apiClient";

/** The thumbnail that will go out with this project (the last one chosen on the Export page or saved from the Studio), so the
 * person can see before publishing that their choice was kept. */
export function ChosenThumbnail({ projectId }: { projectId: string }) {
  const [url, setUrl] = useState<string | null>(null);
  const [state, setState] = useState<"loading" | "none" | "candidate" | "chosen">("loading");

  useEffect(() => {
    let alive = true;
    let made = "";
    apiFetch<{ artifact_id: string | null; chosen?: boolean }>(`/export/thumbnail/current?project_id=${projectId}&platform=youtube`)
      .then(async (cur) => {
        if (!cur.artifact_id) { if (alive) setState("none"); return; }
        const blob = await apiFetchBlob(`/projects/${projectId}/versions/${cur.artifact_id}/download`);
        made = URL.createObjectURL(blob);
        if (alive) { setUrl(made); setState(cur.chosen ? "chosen" : "candidate"); }
      })
      .catch(() => alive && setState("none"));
    return () => { alive = false; if (made) URL.revokeObjectURL(made); };
  }, [projectId]);

  if (state === "loading") return null;
  return (
    <div className="mb-4 flex items-center gap-3 rounded-lg border-2 border-primary/30 bg-card p-3 text-sm">
      {url ? <img src={url} alt="Thumbnail that will be attached" className="h-16 w-28 shrink-0 rounded-md object-cover ring-1 ring-border" />
        : <span className="flex h-16 w-28 shrink-0 items-center justify-center rounded-md bg-secondary text-muted-foreground"><ImageIcon size={18} /></span>}
      <div className="min-w-0 flex-1">
        <p className="font-semibold text-foreground">
          {state === "chosen" ? "This thumbnail goes out with your YouTube video" : state === "candidate" ? "No thumbnail picked yet: this suggestion would be used" : "No thumbnail yet"}
        </p>
        <p className="text-xs text-muted-foreground">Facebook Reels do not accept a custom cover from apps, so this applies to YouTube.</p>
      </div>
      <Link to="/export" className="shrink-0 rounded-lg border-2 border-primary px-3 py-1.5 text-xs font-bold text-primary hover:bg-primary hover:text-primary-foreground">
        {state === "none" ? "Make one" : "Change"}
      </Link>
    </div>
  );
}
