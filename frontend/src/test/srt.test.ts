import { describe, expect, it } from "vitest";
import { parseSrt, serializeSrt } from "@/lib/srt";

const SAMPLE = "1\n00:00:00,000 --> 00:00:01,200\nHello there\n\n2\n00:00:01,200 --> 00:00:02,500\nsecond cue\nwith two lines\n";

describe("caption editor SRT", () => {
  it("reads every cue with its times and text", () => {
    const cues = parseSrt(SAMPLE);
    expect(cues).toHaveLength(2);
    expect(cues[0]).toEqual({ index: 1, start: "00:00:00,000", end: "00:00:01,200", text: "Hello there" });
    expect(cues[1].text).toBe("second cue\nwith two lines");
  });
  it("round-trips: parse then serialize gives the same cues back", () => {
    expect(parseSrt(serializeSrt(parseSrt(SAMPLE)))).toEqual(parseSrt(SAMPLE));
  });
  it("renumbers cues from 1 on save, so a deleted cue leaves no gap", () => {
    const cues = parseSrt(SAMPLE).slice(1);
    expect(serializeSrt(cues).startsWith("1\n00:00:01,200")).toBe(true);
  });
  it("accepts Windows line endings and skips damaged blocks instead of failing", () => {
    expect(parseSrt(SAMPLE.replace(/\n/g, "\r\n"))).toHaveLength(2);
    expect(parseSrt("garbage\n\n1\nnot a time\ntext")).toEqual([]);
    expect(parseSrt("")).toEqual([]);
  });
  it("keeps non-Latin text", () => {
    expect(parseSrt("1\n00:00:00,000 --> 00:00:01,000\nیہ اردو ہے")[0].text).toBe("یہ اردو ہے");
  });
});
