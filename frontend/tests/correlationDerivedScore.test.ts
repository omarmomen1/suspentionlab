import { describe, expect, it } from "vitest";
import {
  DERIVED_RH_FL,
  DERIVED_SCORE_CLIPPED,
  DERIVED_SCORE_HEADLINE,
  DERIVED_VERT_G,
  NO_MEASURED_VERTICAL_G,
  derivedChannelScoreNote,
} from "../lib/correlationDerivedChannels";
import { correlationVerdictView } from "../components/correlation/CorrelationVerdictRail";

const derived = { vert_g: DERIVED_VERT_G, rh_fl: DERIVED_RH_FL };

describe("a synthesized channel is never scored", () => {
  it("says what was compared for a derived vertical G", () => {
    expect(derivedChannelScoreNote("vert_g", derived)).toBe(DERIVED_SCORE_HEADLINE);
  });

  it("adds the clipping sentence when the derived trace saturates", () => {
    expect(derivedChannelScoreNote("vert_g", derived, true)).toBe(`${DERIVED_SCORE_HEADLINE} ${DERIVED_SCORE_CLIPPED}`);
  });

  it("returns nothing for a measured channel", () => {
    expect(derivedChannelScoreNote("lat_g", derived)).toBeNull();
    expect(derivedChannelScoreNote(undefined, derived)).toBeNull();
  });

  it("refuses a score for any other derived channel too", () => {
    expect(derivedChannelScoreNote("rh_fl", derived)).toContain("Not scored");
  });

  it("keeps the wording for a file with no measured vertical G", () => {
    expect(NO_MEASURED_VERTICAL_G).toBe("Not scored: this file has no measured vertical G channel");
  });
});

describe("verdict view with a derived channel", () => {
  const scored = { channels: [{ channel_key: "vert_g" }] };

  it("never reports CORRELATED, even at a high R-squared", () => {
    const v = correlationVerdictView({
      data: scored,
      activeR2: 0.99,
      referenceIsSynthetic: false,
      derivedScoreNote: DERIVED_SCORE_HEADLINE,
    });
    expect(v.scoreState).toBe("not_scored");
    expect(v.verdictAllowed).toBe(false);
    expect(v.chip.label).toBe("NOT SCORED");
    expect(v.railStatus).toBeNull();
    expect(v.railLabel).toBe("NOT SCORED");
  });

  it("still scores a measured channel normally", () => {
    const v = correlationVerdictView({ data: scored, activeR2: 0.99, referenceIsSynthetic: false });
    expect(v.scoreState).toBe("good");
    expect(v.chip.label).toBe("CORRELATED");
  });
});
