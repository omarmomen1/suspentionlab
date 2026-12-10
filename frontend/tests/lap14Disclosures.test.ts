/**
 * The 14-DOF page must print what the solver said about its own numbers.
 *
 * The defect this pins: the aero map's own verdict ("outside validated envelope") was
 * computed and then dropped on this path, so a lap that ran 89.7% of its length below the
 * map's 20 mm floor came back with `solver_warnings: []` and the page said nothing. The
 * payload now carries the verdict; these tests hold the page to printing it.
 */
import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { lap14Disclosures, type Lap14Payload } from "../lib/v2/lap14";
import { lap14Report } from "../lib/report/lap14";

const page = readFileSync(join(__dirname, "..", "app", "14dof", "page.tsx"), "utf8");

const EXTRAPOLATION =
  "Aerodynamic model extrapolated: 865 of 964 samples (89.7%, 8.64 s of a 9.63 s lap) sit below the map's validated floor, which starts at 20.0 mm front ride height. The front reached 5.00 mm.";
const FLOOR = "Ride height is floored: front 89 of 964 samples are on the solver's 5.0 mm floor.";

function payload(over: Partial<Lap14Payload> = {}): Lap14Payload {
  return {
    status: "ok",
    lap_completed: true,
    total_time_s: 9.634,
    telemetry: {},
    ...over,
  };
}

describe("lap14Disclosures", () => {
  it("returns nothing to show when the solver raised nothing", () => {
    const d = lap14Disclosures(payload({ solver_warnings: [], validity_record: { status: "SIMULATION_ESTIMATE", extrapolation_status: false } }));
    expect(d.warnings).toEqual([]);
    expect(d.status).toBe("SIMULATION_ESTIMATE");
    expect(d.extrapolated).toBe(false);
  });

  it("carries the solver's warnings through unchanged and says the run was extrapolated", () => {
    const d = lap14Disclosures(
      payload({ solver_warnings: [EXTRAPOLATION, FLOOR], validity_record: { status: "EXTRAPOLATED", extrapolation_status: true } })
    );
    expect(d.warnings).toEqual([EXTRAPOLATION, FLOOR]);
    expect(d.status).toBe("EXTRAPOLATED");
    expect(d.extrapolated).toBe(true);
  });

  it("survives a payload with no disclosure fields at all", () => {
    expect(lap14Disclosures(payload())).toEqual({ warnings: [], status: null, extrapolated: false });
    expect(lap14Disclosures(null)).toEqual({ warnings: [], status: null, extrapolated: false });
  });

  it("drops empty strings rather than rendering a blank bullet", () => {
    expect(lap14Disclosures(payload({ solver_warnings: ["", EXTRAPOLATION] })).warnings).toEqual([EXTRAPOLATION]);
  });
});

describe("/14dof page", () => {
  it("mounts the disclosure block and drives it from the payload, not from a constant", () => {
    expect(page).toContain("lap14Disclosures(result)");
    expect(page).toContain('data-testid="lap14-disclosures"');
    expect(page).toContain("disclosures.warnings.map");
    expect(page).toContain("disclosures.extrapolated");
  });

  it("says the warnings do not change the numbers", () => {
    expect(page).toContain("they do not change any of them");
  });
});

describe("the export", () => {
  it("prints the run's warnings as caveats, so a document cannot lose them", () => {
    const doc = lap14Report({
      result: payload({ solver_warnings: [EXTRAPOLATION, FLOOR], validity_record: { status: "EXTRAPOLATED", extrapolation_status: true } }),
      knownLimits: ["Known limit A."],
    });
    expect(doc.caveats).toContain(EXTRAPOLATION);
    expect(doc.caveats).toContain(FLOOR);
    expect(doc.caveats).toContain("Known limit A.");
  });

  it("adds nothing when the run raised nothing", () => {
    const doc = lap14Report({ result: payload({ solver_warnings: [] }), knownLimits: ["Known limit A."] });
    expect(doc.caveats.filter((c) => c.includes("Aerodynamic model extrapolated"))).toEqual([]);
  });
});
