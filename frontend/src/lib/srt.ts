// Minimal SRT parse/serialize for the caption editor (Export.tsx) — just
// enough to let a user fix a word or two per cue and send the whole file
// back to /export/recaption. Not a general-purpose subtitle library.

export interface Cue {
  index: number;
  start: string; // "HH:MM:SS,mmm"
  end: string;
  text: string;
}

export function parseSrt(srt: string): Cue[] {
  const blocks = srt.replace(/\r\n/g, "\n").trim().split(/\n\n+/);
  const cues: Cue[] = [];
  for (const block of blocks) {
    const lines = block.split("\n");
    if (lines.length < 2) continue;
    const index = Number(lines[0].trim());
    const timing = lines[1].match(/(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})/);
    if (!timing) continue;
    cues.push({ index: Number.isFinite(index) ? index : cues.length + 1, start: timing[1], end: timing[2], text: lines.slice(2).join("\n") });
  }
  return cues;
}

export function serializeSrt(cues: Cue[]): string {
  return cues.map((c, i) => `${i + 1}\n${c.start} --> ${c.end}\n${c.text}`).join("\n\n") + "\n";
}
