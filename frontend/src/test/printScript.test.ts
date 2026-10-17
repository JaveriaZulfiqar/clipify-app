import { describe, expect, it } from "vitest";
import { escapeHtml, scriptHtml } from "@/lib/printScript";

describe("script PDF page", () => {
  it("escapes markup so a script cannot inject HTML", () => {
    expect(escapeHtml('<img src=x onerror="alert(1)">&')).toBe("&lt;img src=x onerror=&quot;alert(1)&quot;&gt;&amp;");
    expect(scriptHtml("T", "<script>bad()</script>")).not.toContain("<script>bad()");
  });
  it("makes one paragraph per blank-line block and keeps single line breaks", () => {
    const html = scriptHtml("My title", "First line\nsecond line\n\nNew paragraph");
    expect(html.match(/<p>/g)?.length).toBe(2);
    expect(html).toContain("First line<br>second line");
    expect(html).toContain("<title>My title</title>");
  });
  it("keeps non-Latin text intact", () => {
    expect(scriptHtml("اردو", "یہ ایک ٹیسٹ ہے")).toContain("یہ ایک ٹیسٹ ہے");
  });
});
