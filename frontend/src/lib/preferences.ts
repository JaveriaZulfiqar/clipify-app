import { apiFetch } from "./apiClient";
import { LANGUAGES } from "./languages";

export interface Prefs {
  language: string | null;
  default_style: string | null;
  default_voice: string | null;
  default_presenter?: string | null;
  default_persona?: string | null;
  country?: string | null;
}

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
