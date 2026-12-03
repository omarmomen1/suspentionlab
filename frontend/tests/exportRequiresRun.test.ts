import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const read = (...parts: string[]) => readFileSync(join(__dirname, ...parts), "utf8");

describe("/7dof route", () => {
  const config = read("../next.config.mjs");

  it("redirects the old 7-DOF URL to the full-car page", () => {
    expect(config).toContain('source: "/7dof"');
    expect(config).toContain('destination: "/full-car"');
  });
});

describe("exports before a solver run", () => {
  const fullCar = read("../app/full-car/page.tsx");
  const pdf = read("../components/PDFExport.tsx");
  const data = read("../components/DataExport.tsx");

  it("full-car passes a reason that blocks both exports until there is a run", () => {
    const reason = fullCar.includes('"Run the solver first"');
    expect(reason).toBe(true);
    expect(fullCar).toContain("disabledReason={exportBlockedReason}");
    expect((fullCar.match(/disabledReason=\{exportBlockedReason\}/g) ?? []).length).toBe(2);
  });

  it("the PDF export disables itself and prints the reason", () => {
    expect(pdf).toContain("disabled={exporting || Boolean(disabledReason)}");
    expect(pdf).toContain("{disabledReason && !exportError && (");
  });

  it("the data export disables itself and prints the reason", () => {
    expect(data).toContain("disabled={exporting || !results || Boolean(disabledReason)}");
    expect(data).toContain("{!results && disabledReason && (");
  });
});
