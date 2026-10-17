/** Script as PDF without a PDF library: the browser's "Save as PDF" prints a clean, Unicode-safe page (Urdu, Arabic and other scripts work, which
 *  a Latin-only PDF library would break on). Uses a hidden frame, so a pop-up blocker cannot stop it. */

export function escapeHtml(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

export function scriptHtml(title: string, text: string): string {
  const paragraphs = text
    .split(/\n{2,}|\r\n{2,}/)
    .map((p) => p.trim())
    .filter(Boolean)
    .map((p) => `<p>${escapeHtml(p).replace(/\n/g, "<br>")}</p>`)
    .join("");
  return `<!doctype html><html><head><meta charset="utf-8"><title>${escapeHtml(title)}</title>
<style>@page{margin:22mm}body{font:12pt/1.55 "Helvetica Neue",Arial,"Noto Sans","Noto Naskh Arabic",sans-serif;color:#111}
h1{font-size:18pt;margin:0 0 4mm}.meta{color:#666;font-size:9pt;margin-bottom:8mm}p{margin:0 0 4mm}</style></head>
<body><h1>${escapeHtml(title)}</h1><div class="meta">Script · generated with Clipify · ${new Date().toISOString().slice(0, 10)}</div>${paragraphs}</body></html>`;
}

export function printScriptAsPdf(title: string, text: string): void {
  const frame = document.createElement("iframe");
  frame.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0";
  document.body.appendChild(frame);
  const doc = frame.contentWindow?.document;
  if (!doc || !frame.contentWindow) { frame.remove(); throw new Error("Could not open the print view"); }
  doc.open();
  doc.write(scriptHtml(title, text));
  doc.close();
  frame.onload = null;
  setTimeout(() => {
    frame.contentWindow?.focus();
    frame.contentWindow?.print();
    setTimeout(() => frame.remove(), 60_000);
  }, 250);
}
