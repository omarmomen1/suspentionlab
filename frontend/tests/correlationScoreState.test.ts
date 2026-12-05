import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { correlationScoreState } from "../lib/correlationScoreState";
import CorrelationVerdictRail, { correlationVerdictView } from "../components/correlation/CorrelationVerdictRail";

describe("correlationScoreState", () => {
  it("nothing run is no_data", () => {
    expect(correlationScoreState(null, NaN)).toBe("no_data");
  });
  it("a run with no scored channel is not_scored, never below_bar", () => {
    expect(correlationScoreState({ channels: [] }, NaN)).toBe("not_scored");
    expect(correlationScoreState({}, NaN)).toBe("not_scored");
    expect(correlationScoreState({ channels: null }, 0)).toBe("not_scored");
  });
  it("a scored channel is good at 0.70 and above, below_bar under it", () => {
    expect(correlationScoreState({ channels: [{}] }, 0.7)).toBe("good");
    expect(correlationScoreState({ channels: [{}] }, 0.69)).toBe("below_bar");
    expect(correlationScoreState({ channels: [{}] }, 0.003)).toBe("below_bar");
    expect(correlationScoreState({ channels: [{}] }, NaN)).toBe("below_bar");
  });
});

// Rendered: the same component the correlation page mounts in its left rail, with the
// same view function that drives the cockpit chip.
function rail(data: any, r2: number, synthetic = false) {
  const heroes = [{ label: "R2", value: Number.isFinite(r2) ? r2 : null, decimals: 4 }];
  return renderToStaticMarkup(
    React.createElement(CorrelationVerdictRail, { data, activeR2: r2, referenceIsSynthetic: synthetic, heroes }),
  );
}

describe("correlation verdict rail renders three states", () => {
  it("nothing scored: says NOT SCORED, never UNVERIFIED, FAILED or R2 < 0.70", () => {
    const html = rail({ channels: [] }, NaN);
    expect(html).toContain("NOT SCORED");
    expect(html).not.toContain("UNVERIFIED");
    expect(html).not.toContain("FAILED");
    expect(html).not.toMatch(/R2 &lt; 0\.70|R2 < 0\.70/);
    const v = correlationVerdictView({ data: { channels: [] }, activeR2: NaN, referenceIsSynthetic: false });
    expect(v.chip).toEqual({ label: "NOT SCORED", tone: "idle" });
  });
  it("scored below 0.70: says UNVERIFIED (R2 < 0.70) and the chip is bad", () => {
    const html = rail({ channels: [{}] }, 0.42);
    expect(html).toMatch(/UNVERIFIED \(R2 (&lt;|<) 0\.70\)/);
    expect(html).toContain("0.4200");
    expect(html).not.toContain("NOT SCORED");
    expect(correlationVerdictView({ data: { channels: [{}] }, activeR2: 0.42, referenceIsSynthetic: false }).chip.tone).toBe("bad");
  });
  it("scored at or above 0.70: says CORRELATED and no UNVERIFIED", () => {
    const html = rail({ channels: [{}] }, 0.93);
    expect(html).toContain("CORRELATED");
    expect(html).not.toContain("UNVERIFIED");
    expect(html).not.toContain("NOT SCORED");
    expect(correlationVerdictView({ data: { channels: [{}] }, activeR2: 0.93, referenceIsSynthetic: false }).chip.label).toBe("CORRELATED");
  });
  it("synthetic reference still blocks a verdict when scored", () => {
    expect(rail({ channels: [{}] }, 0.93, true)).toContain("SAMPLE - NO VERDICT");
  });
  it("nothing run shows no verdict wording", () => {
    const html = rail(null, NaN);
    expect(html).not.toContain("UNVERIFIED");
    expect(html).not.toContain("NOT SCORED");
  });
});
