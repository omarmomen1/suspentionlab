import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const read = (p: string) => fs.readFileSync(path.join(root, p), "utf8");

/**
 * At 390 the workspace status bar pushed the whole page sideways: /full-car scrolled to 461 px and
 * /handling to 432 px against a 390 viewport, the VEHICLE label collapsed into a four-line stack
 * and its value ran off the right edge. It hit exactly the two pages whose vehicle string is
 * longest, so it was not a rare state.
 *
 * The cause was a flex row that could not shrink: the label's wrapper is a flex item, and a flex
 * item's default `min-width: auto` refuses to go below its content width, so a long value widened
 * the row instead of wrapping inside it.
 */
describe("the workspace status bar fits a phone", () => {
  it("lets the vehicle and setup rows wrap instead of widening the page", () => {
    const bar = read("components/WorkspaceStatusBar.tsx");
    expect(bar).toContain('className="flex flex-wrap items-center gap-1.5 text-gray-300 min-w-0" title={pageVehicle');
    expect(bar).toContain('className="flex flex-wrap items-center gap-1.5 text-gray-300 min-w-0" title={`Active Setup');
  });

  it("lets the label shrink below its content width and wrap inside it", () => {
    const label = read("components/TruncatedLabel.tsx");
    expect(label).toContain("inline-block min-w-0 break-words align-baseline");
    expect(label).toContain('className="min-w-0 sm:hidden"');
    expect(label).toContain('className="hidden min-w-0 sm:inline"');
  });

  it("does not put the long value back behind a sideways scroll", () => {
    const bar = read("components/WorkspaceStatusBar.tsx");
    expect(bar).not.toContain("overflow-x-auto");
  });
});
