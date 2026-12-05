import { apiFetch } from "./apiClient";
import { LANGUAGES } from "./languages";

export interface Prefs {
  language: string | null;
  default_style: string | null;
  default_voice: string | null;       // "casual-female": tone and gender
  default_presenter?: string | null;  // "" faceless, "avatar", "photoreal"
  default_persona?: string | null;    // narrator persona used when a channel has none of its own
  country?: string | null;            // ISO code the trending ideas are tuned to; null until chosen
}

// Saved preferences are applied as the starting values of the Script, Voice and Video pages (a template or an earlier choice in the same project
// still wins). One cached request per page load; the dialog resets it after saving.
let cache: Promise<Prefs | null> | null = null;

export function loadPreferences(): Promise<Prefs | null> {
  if (!cache) cache = apiFetch<Prefs>("/preferences").catch(() => null);
  return cache;
}
export function resetPreferencesCache(): void { cache = null; }

export function languageCodeFromLabel(label: string | null | undefined): string | undefined {
  return LANGUAGES.find((l) => l.label === label)?.code;
}

export function splitVoice(value: string | null | undefined): { tone: string; gender: string } | undefined {
  const m = /^(formal|casual|energetic)-(male|female)$/.exec(value ?? "");
  return m ? { tone: m[1], gender: m[2] } : undefined;
}
