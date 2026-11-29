import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";

const read = (p: string) => fs.readFileSync(path.join(__dirname, "..", p), "utf-8");

describe("API error states are announced and never swallowed", () => {
  it("telemetry errors are role=alert", () => {
    const s = read("app/telemetry/page.tsx");
    expect((s.match(/role="alert"/g) ?? []).length).toBeGreaterThanOrEqual(3);
  });
  it("sensitivity shows a fixed message, not String(err), and announces it", () => {
    const s = read("app/sensitivity/page.tsx");
    expect(s).not.toContain("String(err)");
    expect(s).toContain('role="alert"');
  });
  it("setup-engineering diagnosis failure is shown to the user, not only console.error", () => {
    const s = read("app/setup-engineering/page.tsx");
    expect(s).toContain("setDiagnoseError(");
    expect(s).toMatch(/diagnoseError && \(\s*<p role="alert"/);
  });
});
