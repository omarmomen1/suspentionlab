import { describe, expect, it } from "vitest";
import { correlationTuningView, overallR2Label } from "../lib/correlationTuning";

describe("correlationTuningView", () => {
  it("never invents c, k_s when the backend sent no params", () => {
    const v = correlationTuningView({ suggested_investigation_params: [], dominant_discrepancy: "Not assessed: no measured channel was compared" });
    expect(v.params).toEqual([]);
    expect(v.assessed).toBe(false);
    expect(v.discrepancy).toMatch(/Not assessed/);
  });
  it("missing or malformed params are empty, not a default", () => {
    expect(correlationTuningView(null).params).toEqual([]);
    expect(correlationTuningView({}).assessed).toBe(false);
    expect(correlationTuningView({ suggested_investigation_params: "c" as any }).params).toEqual([]);
  });
  it("passes backend params and discrepancy through unchanged", () => {
    const v = correlationTuningView({ suggested_investigation_params: ["k_sf", "I_y"], dominant_discrepancy: "Pitch-plane damping balance" });
    expect(v).toEqual({ assessed: true, discrepancy: "Pitch-plane damping balance", params: ["k_sf", "I_y"] });
  });
  it("the backend's literal 'None' is no discrepancy", () => {
    expect(correlationTuningView({ dominant_discrepancy: "None" }).discrepancy).toBeNull();
  });
});

describe("overallR2Label", () => {
  it("null or NaN reads Not scored, never 0", () => {
    expect(overallR2Label(null)).toBe("Not scored");
    expect(overallR2Label(undefined)).toBe("Not scored");
    expect(overallR2Label(NaN)).toBe("Not scored");
    expect(overallR2Label(0)).toBe("0.000");
    expect(overallR2Label(0.8123)).toBe("0.812");
  });
});

import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import SuggestedTuningCard from "../components/correlation/SuggestedTuningCard";

describe("SuggestedTuningCard (rendered)", () => {
  it("empty backend result renders Not assessed and the discrepancy, with no c, k_s", () => {
    const html = renderToStaticMarkup(
      React.createElement(SuggestedTuningCard, { data: { dominant_discrepancy: "Not assessed: no measured channel was compared", suggested_investigation_params: [] } }),
    );
    expect(html).toContain("correlation-dominant-discrepancy");
    expect(html).toContain("no measured channel was compared");
    expect(html).not.toContain("Not assessed: ");
    expect(html.match(/Not assessed/g)?.length).toBe(1);
    expect(html.indexOf(">Not assessed<")).toBeLessThan(html.indexOf("no measured channel"));
    expect(html).not.toContain("c, k_s");
  });
  it("a real result renders the backend params", () => {
    const html = renderToStaticMarkup(
      React.createElement(SuggestedTuningCard, { data: { dominant_discrepancy: "Pitch-plane damping balance", suggested_investigation_params: ["k_sf", "c_f"] } }),
    );
    expect(html).toContain("Pitch-plane damping balance");
    expect(html).toContain("k_sf, c_f");
  });
});
