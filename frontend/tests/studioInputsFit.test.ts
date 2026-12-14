import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const read = (p: string) => fs.readFileSync(path.join(root, p), "utf8");

/**
 * The Studio's right-hand column is 280 px wide (components/studio/StudioShell.tsx) and
 * everything the "All inputs" card reveals is rendered inside it. A child wider than the
 * column is not clipped by the page: the card grows a horizontal scrollbar and the child's
 * right edge sits past the window.
 *
 * Measured on b90407d6 at 1440 with the inputs open: `aside[data-testid="setup-control-rail"]`
 * was 320 px wide (`lg:w-80`), left 1143, right 1463 — 23 px past the 1440 viewport — inside a
 * 278 px content box, so 50 px of the rail sat off screen behind the card's own scrollbar.
 */
const COLUMN_WIDTH_PX = 280;

const SCALE_WIDTHS: Record<string, number> = { "72": 288, "80": 320, "96": 384 };

function fixedWidthsPx(source: string): number[] {
  const out: number[] = [];
  for (const m of source.matchAll(/\b(?:[a-z]+:)?w-\[(\d+)px\]/g)) out.push(Number(m[1]));
  for (const m of source.matchAll(/\b(?:[a-z]+:)?w-(72|80|96)\b/g)) out.push(SCALE_WIDTHS[m[1]]);
  return out;
}

function walkTsx(dir: string): string[] {
  const out: string[] = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...walkTsx(full));
    else if (entry.name.endsWith(".tsx")) out.push(full);
  }
  return out;
}

describe("Studio inputs fit the column they open in", () => {
  it("keeps the numbers column at 280 px, which is the width its children must fit", () => {
    const shell = read("components/studio/StudioShell.tsx");
    expect(shell).toContain(`lg:w-[${COLUMN_WIDTH_PX}px]`);
  });

  it("gives the setup control rail its column's width instead of a fixed 320 px", () => {
    const rail = read("components/apexsim/SetupControlRail.tsx");
    expect(fixedWidthsPx(rail), "the rail declares a fixed width").toEqual([]);
    expect(rail).toContain(
      'className="flex w-full flex-col gap-3 rounded border border-hairline bg-panel p-4"',
    );
  });

  it("declares no fixed width past the column anywhere under components/apexsim", () => {
    const tooWide: string[] = [];
    for (const file of walkTsx(path.join(root, "components/apexsim"))) {
      const rel = path.relative(root, file);
      for (const w of fixedWidthsPx(fs.readFileSync(file, "utf8"))) {
        if (w > COLUMN_WIDTH_PX) tooWide.push(`${rel}: ${w}px`);
      }
    }
    expect(tooWide, `fixed widths wider than the ${COLUMN_WIDTH_PX}px column`).toEqual([]);
  });
});
