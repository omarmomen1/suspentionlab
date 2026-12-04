import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { correlationExcitation } from "../lib/correlationExcitation";

const src = readFileSync(
  path.resolve(process.cwd(), "../src/suspensionlab/backend/services/telemetry_correlation_service.py"),
  "utf8",
);
const page = readFileSync(path.resolve(process.cwd(), "app/correlation/page.tsx"), "utf8");

describe("correlation excitation disclosure", () => {
  it("every model except the lap sim says its input is synthetic and not the user's", () => {
    for (const m of ["quarter_car", "half_car", "full_car", "handling", "digital_twin"]) {
      const e = correlationExcitation(m);
      expect(e.kind).toBe("synthetic");
      expect(e.text).toMatch(/synthetic/);
      expect(e.text).toMatch(/not your/);
    }
    expect(correlationExcitation("lap_sim").kind).toBe("from_upload");
  });

  it("the stated amplitudes and frequencies are the ones the service uses", () => {
    expect(src).toMatch(/profile_type="sine", amplitude=0\.0125, frequency=1\.82/);
    expect(src).toMatch(/profile_type="sine", amplitude=0\.0125, frequency=1\.8,/);
    expect(src).toMatch(/0\.0125 \* np\.sin\(2 \* np\.pi \* 1\.8 \*/);
    expect(src).toMatch(/0\.018 \* np\.cos\(2 \* np\.pi \* 0\.4 \*/);
    expect(src).toMatch(/0\.025 \* np\.sin\(2 \* np\.pi \* 0\.25 \*/);
    expect(src).toMatch(/0\.045 \* np\.sin\(0\.35 \* t\)/);
    expect(src).toMatch(/throttle_func=lambda t: 0\.25/);
    expect(correlationExcitation("quarter_car").text).toMatch(/12\.5 mm.*1\.82 Hz/);
    expect(correlationExcitation("half_car").text).toMatch(/12\.5 mm.*1\.8 Hz/);
    expect(correlationExcitation("full_car").text).toMatch(/18 mm at 0\.4 Hz.*25 mm at 0\.25 Hz/);
  });

  it("the page shows the excitation and any channels the backend did not score", () => {
    expect(page).toContain("correlationExcitation(selectedModel)");
    expect(page).toContain("channels_not_measured");
    expect(page).toContain("Not measured, not scored");
  });
});
