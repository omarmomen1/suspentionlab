import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";

import {
  ISO_UNCOMFORTABLE_LIMIT,
  buildDecisionFacts,
  damperRateForZeta,
  decisionTexts,
  mechanismFor,
  recommendationFor,
  trustLineFor,
  verdictFor,
  type DecisionFacts,
} from "../lib/decisionWording";

/**
 * The facts the card is written from, built the way the card builds them: from a solver
 * response, through the same function (lib/decisionWording.buildDecisionFacts).
 *
 * The response is a captured run, not typed numbers: frontend/tests/fixtures/quarterCarDefaultRun.json
 * holds the output of run_quarter_car_analysis for the page's default payload, and
 * tests/test_quarter_car_card_fixture_is_solver_output.py re-runs the solver in CI and fails if
 * those numbers move. That is what stops this file from testing the formatter against itself.
 */
const SOLVER_RUN = JSON.parse(
  readFileSync(join(__dirname, "fixtures", "quarterCarDefaultRun.json"), "utf8"),
) as Record<string, unknown>;

const DEFAULT_PARAMS = {
  m_s: 300, m_u: 35, k_s: 25000, c: 2050, k_t: 200000, MR: 0.85, c_t: 0,
  road_profile: "step", amplitude: 0.02, frequency: 2.0, duration: 5.0, iso_class: "B", speed_mps: 20,
};

function facts(overrides: Partial<DecisionFacts> = {}): DecisionFacts {
  return {
    ...buildDecisionFacts({
      results: SOLVER_RUN,
      params: DEFAULT_PARAMS,
      validityTier: "UNVALIDATED",
      validityScore: null,
    }).facts,
    ...overrides,
  };
}

describe("the fallback recommendation stops short of a sign-off", () => {
  it("says what was computed and what that does not mean", () => {
    const text = recommendationFor(facts());

    expect(text).toContain("Every threshold this model checks is inside its limit");
    expect(text).toContain("0.342");
    expect(text).toContain("uncorrelated 2-DOF quarter car");
    expect(text).toContain("It is not a Pareto optimum, and it is not a vehicle sign-off.");
  });

  it("no longer claims an optimal Pareto window or that the setup is safe", () => {
    const text = recommendationFor(facts());

    expect(text).not.toContain("safe for vehicle sign-off");
    expect(text).not.toContain("optimal Pareto ride-comfort");
    expect(text.toLowerCase()).not.toContain("safe");
  });
});

describe("each recommendation branch names the target it compares against", () => {
  it("out of domain: extrapolation, not a result to set up on", () => {
    const text = recommendationFor(facts({ validityTier: "OUT-OF-DOMAIN", validityScore: 40 }));
    expect(text).toContain("outside the validity checks for this model");
    expect(text).toContain("40%");
    expect(text).toContain("Treat the numbers below as extrapolation");
  });

  it("low damping: a target inside the model, at the damper, not a measured optimum", () => {
    const text = recommendationFor(facts({ zeta: 0.18 }));
    expect(text).toContain("zeta = 0.180 is low");
    expect(text).toContain("about 1933 Ns/m at the damper");
    expect(text).toContain("not a measured optimum");
  });

  it("high damping: same shape, upward target", () => {
    const text = recommendationFor(facts({ zeta: 0.9 }));
    expect(text).toContain("zeta = 0.900 is high");
    expect(text).toContain("about 2578 Ns/m at the damper");
    expect(text).toContain("not a measured optimum");
  });

  it("stiff body mode: the 1.1 to 1.4 Hz band is a convention, not a result", () => {
    const text = recommendationFor(facts({ fNHz: 2.2 }));
    expect(text).toContain("2.20 Hz");
    expect(text).toContain("1.1 to 1.4 Hz band");
    expect(text).toContain("design convention, not a result of this run");
  });

  it("travel past the model's clearance: the model has no bump stop unless configured", () => {
    const text = recommendationFor(facts({ travelMaxMm: 84.2 }));
    expect(text).toContain("84.2 mm of suspension travel");
    expect(text).toContain("no bump stop unless one is configured");
  });

  it("harsh ride: names the two things this model actually has, and no rebound split", () => {
    const text = recommendationFor(facts({ accelRms: ISO_UNCOMFORTABLE_LIMIT }));
    expect(text).toContain("0.630 m/s^2 RMS, Wk-weighted");
    expect(text).toContain("no separate rebound adjustment");
  });
});

describe("the damper rate that reaches a damping target is arithmetic on the card's own numbers", () => {
  it("inverts c_w = c x MR^2 for zeta 0.3 and 0.4", () => {
    // 4655.641738793912 x 0.3 / 0.85^2 = 1933.13 -> 1933 ; x 0.4 -> 2577.5 -> 2578
    expect(damperRateForZeta(facts(), 0.3)).toBe(1933);
    expect(damperRateForZeta(facts(), 0.4)).toBe(2578);
  });
});

describe("the trust line never upgrades an unvalidated run", () => {
  it("no validity report: says so plainly", () => {
    const text = trustLineFor(facts());
    expect(text).toContain("! UNVALIDATED");
    expect(text).toContain("no validity report was produced for this run");
    expect(text).toContain("not a validated result");
  });

  it("out of domain: uncalibrated predictions", () => {
    const text = trustLineFor(facts({ validityTier: "OUT-OF-DOMAIN", validityScore: 40 }));
    expect(text).toContain("OUT-OF-DOMAIN");
    expect(text).toContain("exceed the model's validity bounds");
  });

  it("validated only when the run carries a measured-data comparison", () => {
    const text = trustLineFor(facts({ validityTier: "VALIDATED", validityScore: 100 }));
    expect(text).toContain("carries a measured-data comparison");
    expect(text).not.toContain("High-fidelity");
  });
});

describe("the verdict names the weighting it actually used", () => {
  it("Wk-weighted numbers say Wk", () => {
    const { label, desc } = verdictFor(facts({ accelRms: 0.2 }));
    expect(label).toBe("EXCELLENT (ISO 2631-1 Wk)");
    expect(desc).toContain("Wk-weighted");
  });

  it("unweighted numbers say so and call the ISO comparison approximate", () => {
    const { label, desc } = verdictFor(facts({ accelRms: 0.2, accelIsIsoWeighted: false }));
    expect(label).toBe("EXCELLENT (unweighted RMS)");
    expect(desc).toContain("not Wk-weighted");
    expect(desc).toContain("approximate");
  });

  it("no RMS at all: nothing is compared", () => {
    const { label, desc } = verdictFor(facts({ accelRms: null }));
    expect(label).toBe("NEUTRAL / BASELINE");
    expect(desc).toContain("produced no body acceleration RMS");
  });
});

describe("the mechanism says when a number is the uncoupled estimate", () => {
  it("marks an estimated zeta and frequency", () => {
    const text = mechanismFor(facts({ zetaFromSolver: false, fNFromSolver: false }));
    expect(text).toContain("(uncoupled estimate)");
  });

  it("does not mark solver values", () => {
    const text = mechanismFor(facts());
    expect(text).not.toContain("uncoupled estimate");
  });
});

describe("provenance is this run's own or says it is missing", () => {
  it("uses the values the run reported", () => {
    // Build commit and run id are job metadata, not model output: the captured fixture comes
    // from the solver itself and has neither, so this case supplies them explicitly and the
    // numbers still come from the captured run.
    const { provenance } = decisionTexts(
      facts({
        buildLabel: "6fdcb4f80d54c929db7a2f8f0abbd1a5a52288e8",
        runId: "1416db4a-8e5fa958",
      }),
    );
    expect(provenance.build).toBe("6fdcb4f80d54c929db7a2f8f0abbd1a5a52288e8");
    expect(provenance.solver).toBe("LSODA");
    expect(provenance.model).toBe("QuarterCar 2-DOF Lumped Parameter Core (quarter-car-2dof-v3.0)");
    expect(provenance.run).toBe("1416db4a-8e5fa958");
  });

  it("never invents a build, model version or solver", () => {
    const { provenance } = decisionTexts(
      facts({ buildLabel: null, modelVersion: null, solverLabel: null, runId: null }),
    );
    expect(provenance.build).toBe("not reported by this run");
    expect(provenance.solver).toBe("not reported by this run");
    expect(provenance.run).toBe("not reported by this run");
    expect(provenance.model).toContain("not reported by this run");
    expect(JSON.stringify(provenance)).not.toContain("git-2026.09.pro");
    expect(JSON.stringify(provenance)).not.toContain("v2.4.0-prod");
    expect(JSON.stringify(provenance)).not.toContain("BDF");
  });
});
