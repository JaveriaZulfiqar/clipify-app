// Shared between Script.tsx (sends the label — script.py interpolates it
// straight into an LLM prompt as free text) and Voice.tsx (sends the code —
// voice.py's LANGUAGE_VOICE_MAP is keyed by it) so both pickers offer the
// same list from one source of truth.
export interface LanguageOption {
  code: string;
  label: string;
}

export const LANGUAGES: LanguageOption[] = [
  { code: "en", label: "English" },
  { code: "es", label: "Spanish" },
  { code: "fr", label: "French" },
  { code: "de", label: "German" },
  { code: "hi", label: "Hindi" },
  { code: "pt", label: "Portuguese" },
  { code: "ar", label: "Arabic" },
  { code: "ja", label: "Japanese" },
  { code: "ko", label: "Korean" },
  { code: "zh", label: "Chinese" },
  { code: "ru", label: "Russian" },
  { code: "it", label: "Italian" },
  { code: "id", label: "Indonesian" },
  { code: "tr", label: "Turkish" },
  { code: "ur", label: "Urdu" },
];

export function languageLabel(code: string): string {
  return LANGUAGES.find((l) => l.code === code)?.label ?? "English";
}
