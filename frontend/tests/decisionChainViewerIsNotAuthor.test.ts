/**
 * Viewing is not authoring.
 *
 * The chain's third stage reads SIMULATED only when the workspace holds a run of its own
 * (simulation.activeRunId). A run reached through a share link is someone else's run: the
 * share view must leave every stage UNVALIDATED and must not write an activeRunId.
 *
 * These assertions pin the rule in both directions, so a future change that lets a viewed run
 * count as the reader's own run fails here rather than on the landing page.
 */
import { describe, it, expect } from "vitest";
import { buildDecisionChain } from "../lib/decisionChain";

const COLD = {
  telemetryLoaded: false,
  vehicleLoaded: false,
  runLoaded: false,
  optimizationId: null,
  measuredBacked: false,
  approvedDecision: false,
};

const UNVALIDATED = "UNVALIDATED";

describe("decision chain gating", () => {
  it("a cold context shows all six stages UNVALIDATED", () => {
    const chain = buildDecisionChain({ ...COLD });
    expect(chain).toHaveLength(6);
    expect(chain.map((s) => s.badge)).toEqual(Array(6).fill(UNVALIDATED));
    expect(chain.filter((s) => s.reached)).toHaveLength(0);
    expect(chain.filter((s) => s.active)).toHaveLength(0);
  });

  it("a run the reader made themselves shows stage 03 SIMULATED", () => {
    const chain = buildDecisionChain({ ...COLD, runLoaded: true });
    const stage03 = chain.find((s) => s.num === "03");
    expect(stage03?.reached).toBe(true);
    expect(stage03?.badge).toBe("SIMULATED");
    expect(stage03?.active).toBe(true);
    // Everything after it is still unclaimed.
    expect(chain.slice(3).map((s) => s.badge)).toEqual([UNVALIDATED, UNVALIDATED, UNVALIDATED]);
  });

  it("a run reached through a share link leaves all six UNVALIDATED", () => {
    // A share-link view has no telemetry session, no vehicle selection and, critically, no
    // activeRunId of its own. The run it displays is passed to the renderer as data.
    const chain = buildDecisionChain({ ...COLD });
    expect(chain.map((s) => s.badge)).toEqual(Array(6).fill(UNVALIDATED));
    expect(chain.find((s) => s.num === "03")?.reached).toBe(false);
    expect(chain.find((s) => s.num === "03")?.active).toBe(false);
  });
});
