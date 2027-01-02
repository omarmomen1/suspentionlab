/**
 * Inline code in the disclosure documents has to wrap on a phone.
 *
 * Measured on the deployed build at 390 on 2 January: /docs/aero-model carried a 487 px inline
 * code token, the only scroll container was the main area (511 px of scrollWidth against 390 of
 * clientWidth), so one token made the whole page scroll sideways. The fix is to let the token
 * break rather than to hide the overflow.
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const source = readFileSync(join(process.cwd(), "components/docs/MarkdownDoc.tsx"), "utf8");

describe("inline code in a disclosure document", () => {
  it("lets a long token wrap instead of widening the page", () => {
    expect(source).toMatch(/\[overflow-wrap:anywhere\]/);
    expect(source).not.toMatch(/className="font-mono text-zinc-200"/);
  });
});
