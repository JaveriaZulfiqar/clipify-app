import { useState, useEffect } from "react";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from "@/components/ui/dialog";
import { apiFetch } from "@/lib/apiClient";
import { resetPreferencesCache } from "@/lib/preferences";

export interface Preferences {
  language: string | null;
  default_style: string | null;
  default_voice: string | null;
  default_presenter?: string | null;
}

const selectClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary";
const labelClass = "text-sm font-medium text-foreground mb-2 block";

const VOICE_OPTIONS = [
  { value: "formal-male",     label: "Guy (Formal Male)" },
  { value: "formal-female",   label: "Aria (Formal Female)" },
  { value: "casual-male",     label: "Andrew (Casual Male)" },
  { value: "casual-female",   label: "Ava (Casual Female)" },
  { value: "energetic-male",  label: "Eric (Energetic Male)" },
  { value: "energetic-female",label: "Michelle (Energetic Female)" },
];

interface PreferencesDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  preferences: Preferences;
  onSaved: (prefs: Preferences) => void;
}

export function PreferencesDialog({ open, onOpenChange, preferences, onSaved }: PreferencesDialogProps) {
  const [language, setLanguage] = useState(preferences.language ?? "English");
  const [style, setStyle] = useState(preferences.default_style ?? "storytelling");
  const [voice, setVoice] = useState(preferences.default_voice ?? "casual-female");
  const [presenter, setPresenter] = useState(preferences.default_presenter ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  // This dialog is always mounted (visibility is CSS-driven via `open`), and
  // `preferences` often finishes loading from the API after this component's
  // first render — re-sync local state whenever the dialog opens or the
  // underlying preferences change, instead of only seeding it once at mount.
  useEffect(() => {
    if (open) {
      setLanguage(preferences.language ?? "English");
      setStyle(preferences.default_style ?? "storytelling");
      setVoice(preferences.default_voice ?? "casual-female");
      setPresenter(preferences.default_presenter ?? "");
    }
  }, [open, preferences]);

  const save = async () => {
    setSaving(true);
    setError("");
    try {
      const updated = await apiFetch<Preferences>("/preferences", {
        method: "PUT",
        body: JSON.stringify({ language, default_style: style, default_voice: voice, default_presenter: presenter }),
      });
      resetPreferencesCache();
      onSaved(updated);
      onOpenChange(false);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not save preferences");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Edit Preferences</DialogTitle>
        </DialogHeader>

        <div className="flex flex-col gap-4 py-2">
          <div>
            <label className={labelClass}>Language</label>
            <select className={selectClass} value={language} onChange={(e) => setLanguage(e.target.value)}>
              <option>English</option>
              <option>Urdu</option>
              <option>Spanish</option>
              <option>French</option>
            </select>
          </div>
          <div>
            <label className={labelClass}>Default Script Style</label>
            <select className={selectClass} value={style} onChange={(e) => setStyle(e.target.value)}>
              <option value="storytelling">Storytelling</option>
              <option value="listicle">Listicle</option>
              <option value="news">News</option>
              <option value="cash-cow">Cash-Cow</option>
              <option value="educational">Educational</option>
              <option value="motivational">Motivational</option>
            </select>
          </div>
          <div>
            <label className={labelClass}>Default Voice</label>
            <select className={selectClass} value={voice} onChange={(e) => setVoice(e.target.value)}>
              {VOICE_OPTIONS.map((v) => <option key={v.value} value={v.value}>{v.label}</option>)}
            </select>
          </div>
          <div>
            <label className={labelClass}>Default Presenter</label>
            <select className={selectClass} value={presenter} onChange={(e) => setPresenter(e.target.value)}>
              <option value="">Faceless (stock footage)</option>
              <option value="avatar">Cartoon avatar</option>
              <option value="photoreal">Photoreal presenter (experimental, non-commercial, slow)</option>
            </select>
          </div>
        </div>

        {error && <p className="text-xs text-red-400">{error}</p>}

        <DialogFooter>
          <button
            onClick={save}
            disabled={saving}
            className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:bg-primary/90 transition-colors disabled:opacity-50"
          >
            {saving ? "Saving…" : "Save Preferences"}
          </button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
