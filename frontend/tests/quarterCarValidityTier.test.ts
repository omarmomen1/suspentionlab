/**
 * The quarter-car's own validity report says it cannot do nonlinear kinematics. That is a
 * property of the model; no parameter value clears it. The page used to turn that single check
 * into OUT-OF-DOMAIN - "Parameters outside physical/solver bounds. Do not use for race
 * decisions" - while every parameter was inside its bound and inside the ride window.
 *
 * The fixture is the backend's own answer for the page's defaults: assess_quarter_car plus the
 * route's ride-domain check, tagged by the route (scope "capability" / "input").
 */
import { describe, expect, it } from "vitest";
import fs from "node:fs";
import path from "node:path";

import { resolveValidityTier, type ValidityReport } from "../components/ModelValidity";

const payloadPath = path.join(import.meta.dirname, "fixtures", "quarterCarValidityDefaults.json");
const defaults: ValidityReport = JSON.parse(fs.readFileSync(payloadPath, "utf8"));

const check = (label: string) => defaults.checks.find((c) => c.label === label);

describe("resolveValidityTier on the quarter-car's own defaults", () => {
  it("does not read out-of-domain while every parameter is inside its bound", () => {
    expect(check("Vehicle parameters validated")?.status).toBe("pass");
    expect(check("Validated ride domain")?.status).toBe("pass");
    expect(resolveValidityTier(defaults)).not.toBe("OUT-OF-DOMAIN");
  });

  it("reads conditional, from its score, on the defaults", () => {
    expect(resolveValidityTier(defaults)).toBe("CONDITIONAL");
  });

  it("still reads out-of-domain when an input check fails", () => {
    const outOfBounds: ValidityReport = {
      ...defaults,
      checks: defaults.checks.map((c) =>
        c.label === "Vehicle parameters validated"
          ? { ...c, status: "fail" as const, detail: "Sprung mass outside 50-600 kg.", scope: "input" as const }
          : c,
      ),
    };
    expect(resolveValidityTier(outOfBounds)).toBe("OUT-OF-DOMAIN");
  });

  it("keeps a capability fail out of the fatal path, so the score decides", () => {
    const weak: ValidityReport = {
      score: 40,
      checks: [
        { label: "Vehicle parameters validated", status: "pass", detail: "", scope: "input" },
        { label: "Nonlinear kinematics", status: "fail", detail: "constant motion ratio", scope: "capability" },
      ],
    };
    expect(resolveValidityTier(weak)).toBe("EXPERIMENTAL");
  });

  it("treats an untagged fail as fatal, so a payload from an older API keeps its meaning", () => {
    const legacy: ValidityReport = {
      score: 90,
      checks: [{ label: "Anything", status: "fail", detail: "" }],
    };
    expect(resolveValidityTier(legacy)).toBe("OUT-OF-DOMAIN");
  });
});
