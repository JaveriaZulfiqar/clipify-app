import { describe, expect, it } from "vitest";
import { LANGUAGES, languageLabel } from "@/lib/languages";
import { languageCodeFromLabel, splitVoice } from "@/lib/preferences";

describe("languages", () => {
  it("offers 15 languages with unique codes", () => {
    expect(LANGUAGES).toHaveLength(15);
    expect(new Set(LANGUAGES.map((l) => l.code)).size).toBe(15);
  });
  it("maps a code to its label and falls back to English for an unknown code", () => {
    expect(languageLabel("ur")).toBe("Urdu");
    expect(languageLabel("xx")).toBe("English");
  });
  it("maps a saved label back to its code, and nothing for an unknown label", () => {
    expect(languageCodeFromLabel("Korean")).toBe("ko");
    expect(languageCodeFromLabel("Klingon")).toBeUndefined();
    expect(languageCodeFromLabel(null)).toBeUndefined();
  });
});

describe("saved voice preference", () => {
  it("splits tone and gender", () => {
    expect(splitVoice("casual-female")).toEqual({ tone: "casual", gender: "female" });
    expect(splitVoice("energetic-male")).toEqual({ tone: "energetic", gender: "male" });
  });
  it("ignores anything that is not a known tone and gender", () => {
    expect(splitVoice("angry-robot")).toBeUndefined();
    expect(splitVoice("casual")).toBeUndefined();
    expect(splitVoice(undefined)).toBeUndefined();
  });
});
