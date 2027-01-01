import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const read = (p: string) => fs.readFileSync(path.join(root, p), "utf8");

/**
 * The studio strip truncated its title and subtitle at every width. At 390 px that cut the
 * subtitle to "Quasi-steady lap solver with coupled aero, mass and sus..." on /lap-sim, which is
 * the sentence telling the reader the lap time is a flying start and is not comparable with the
 * standing-start 14-DOF lap. The frame note directly below it wraps, so truncation was the odd
 * one out.
 *
 * The title now keeps one line only from lg up, so a long title cannot push the strip open. The
 * subtitle wraps at every width: at 1280 the cut fell exactly where the qualifier was ("...not
 * comparable with the standing-start 14-DOF lap on /14dof"), and desktop is the width most
 * customers see.
 */
describe("Studio strip labels are readable at every width", () => {
  it("keeps the title on one line only from lg up, and never truncates the subtitle", () => {
    const shell = read("components/studio/StudioShell.tsx");
    expect(shell).toContain("text-sm font-semibold tracking-wide text-white lg:truncate");
    expect(shell).toContain('<p className="text-xs text-zinc-500">{subtitle}</p>');
  });

  it("does not truncate them unconditionally", () => {
    const shell = read("components/studio/StudioShell.tsx");
    expect(shell).not.toContain('"truncate text-sm font-semibold');
    expect(shell).not.toContain('"truncate text-xs text-zinc-500');
  });

  it("keeps the truncate on the title from lg up, so a long title cannot push the strip wider", () => {
    const shell = read("components/studio/StudioShell.tsx");
    expect((shell.match(/lg:truncate/g) ?? []).length).toBe(1);
  });

  it("never truncates the subtitle, at any width", () => {
    const shell = read("components/studio/StudioShell.tsx");
    expect(shell).not.toMatch(/<p className="[^"]*truncate[^"]*">\{subtitle\}/);
  });
});
