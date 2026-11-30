import { describe, it, expect } from "vitest";
import { isSampleDraft, rankedChanges, SAMPLE_DRAFT } from "../lib/preraceCharts";

describe("prerace chart inputs", () => {
  it("recognises the sample only on an exact match", () => {
    expect(isSampleDraft(SAMPLE_DRAFT)).toBe(true);
    expect(isSampleDraft({ ...SAMPLE_DRAFT, baseLaps: SAMPLE_DRAFT.baseLaps + ", 91.5" })).toBe(false);
    expect(isSampleDraft({ ...SAMPLE_DRAFT, sensText: "" })).toBe(false);
  });
  it("sample is labelled as simulated, never as logged", () => {
    expect(SAMPLE_DRAFT.baseSource).toBe("PREDICTION");
    expect(SAMPLE_DRAFT.candSource).toBe("PREDICTION");
    expect(SAMPLE_DRAFT.baseLabel).toMatch(/sample/);
  });
  it("ranks faster changes first and keeps the avoid list", () => {
    const r = rankedChanges({ do: [{ change: "a", expected_delta_lap_s: -0.05 }, { change: "b", expected_delta_lap_s: -0.12 }], avoid: [{ change: "c", expected_delta_lap_s: 0.04 }] });
    expect(r.map((x) => x.label)).toEqual(["b", "a", "c"]);
  });
});
