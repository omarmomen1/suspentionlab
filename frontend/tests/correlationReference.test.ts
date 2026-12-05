import { describe, expect, it } from "vitest";
import { correlationLegendLabel, correlationReferenceIsSynthetic } from "../lib/correlationReference";

describe("which reference the comparison ran against", () => {
  it("believes the response over the local sample flag", () => {
    expect(correlationReferenceIsSynthetic("uploaded", true)).toBe(false);
    expect(correlationReferenceIsSynthetic("synthetic_canonical", false)).toBe(true);
  });
  it("falls back to the local flag only when the response does not say", () => {
    expect(correlationReferenceIsSynthetic(undefined, true)).toBe(true);
    expect(correlationReferenceIsSynthetic(undefined, false)).toBe(false);
    expect(correlationReferenceIsSynthetic(null, true)).toBe(true);
  });
  it("treats any source that is not 'uploaded' as synthetic, not just the canonical one", () => {
    expect(correlationReferenceIsSynthetic("synthetic_something_new", false)).toBe(true);
    expect(correlationReferenceIsSynthetic("", false)).toBe(true);
  });
  it("labels the legend from that same answer", () => {
    expect(correlationLegendLabel(true)).toBe("SAMPLE (Demo CSV)");
    expect(correlationLegendLabel(false)).toBe("UPLOADED CSV");
  });
});
