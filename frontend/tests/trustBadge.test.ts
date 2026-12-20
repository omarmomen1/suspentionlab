/**
 * Wave 6: Trust Badge & solver provenance guards (static source checks).
 */
import { describe, it, expect } from "vitest";
import * as fs from "fs";
import * as path from "path";

const root = path.resolve(__dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(root, rel), "utf-8");

describe("Wave 6 Trust Badge & Solver Provenance", () => {
  it("TrustBadge component exists and renders verified provenance fields", () => {
    const src = read("components/TrustBadge.tsx");
    expect(src).toContain("solverVersion");
    expect(src).toContain("runId");
    expect(src).toContain("inputSha256");
    expect(src).toContain("Run provenance");
    expect(src).not.toContain("Verified provenance");
    expect(src).toContain('data-testid="trust-badge"');
  });

  it("truncates with a length-relative tail, so a tail of 0 does not repeat the whole value", () => {
    // v.slice(-0) is v.slice(0), which is the entire string: the version printed as
    // its first 20 characters, then "...", then the whole version again. The
    // length-relative form gives an empty tail for 0 and the last N for anything else.
    const src = read("components/TrustBadge.tsx");
    expect(src).toContain("v.slice(v.length - tail)");
    expect(src).not.toContain("v.slice(-tail)");
  });

  it("renders nothing when no provenance fields are present", () => {
    const src = read("components/TrustBadge.tsx");
    expect(src).toMatch(/if \(!sv && !rid && !sha\) return null;/);
  });

  it("is mounted on the kinematics and quarter-car pages (the report shows provenance in its own rail)", () => {
    for (const rel of ["app/kinematics/page.tsx", "app/quarter-car/page.tsx"]) {
      const src = read(rel);
      expect(src, rel).toContain('import TrustBadge from "../../components/TrustBadge"');
      expect(src, rel).toContain("<TrustBadge");
    }
  });

  it("kinematics response type carries the provenance fields", () => {
    const src = read("lib/api_client.ts");
    const block = src.slice(src.indexOf("interface KinematicsSolveResponse"));
    expect(block).toContain("run_id?: string");
    expect(block).toContain("input_sha256?: string");
    expect(block).toContain("solver_version: string");
  });

  it("exported PDF footer carries the honest provenance badge line", () => {
    // The badge is chosen where the document model is built, one builder per studio.
    const src = ["lib/report/legacy.ts", "lib/report/handling.ts", "lib/report/lap14.ts"]
      .map((f) => read(f))
      .join("\n");
    expect(src).toContain("SIMULATION PROVENANCE");
    expect(src).toContain("SIGNED PROVENANCE");
    expect(src).not.toContain("Compliance Certificate");
    expect(src).not.toContain("0.9945");
    expect(src).not.toContain("8-Hour Daily Limit: PASS");
  });
});
