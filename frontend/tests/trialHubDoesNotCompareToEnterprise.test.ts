/**
 * The trial hub compared itself to a tier that is not sold.
 *
 * "Full Application Studios, identical to Enterprise License" is false twice: no Enterprise
 * licence is on sale anywhere in the product, and four flagship capabilities - Engineering
 * Memory, Shared Reports, FMI Co-Sim and audit logs - are Team Pass only, so the trial's
 * studios are not identical to that tier either. The claim is removed rather than reworded,
 * because there is no true comparison to put in its place.
 */
import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(root, rel), "utf8");

describe("the trial hub", () => {
  it("does not compare itself to an Enterprise licence", () => {
    const src = read("app/evaluation/page.tsx");
    expect(src).not.toContain("identical to Enterprise License");
    expect(src).not.toMatch(/identical to Enterprise/i);
  });

  it("still names what the trial actually gets", () => {
    const src = read("app/evaluation/page.tsx");
    expect(src).toContain("Full Application Studios");
    expect(src).toContain("50 Runs Quota");
  });
});
