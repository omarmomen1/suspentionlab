import { describe, expect, it } from "vitest";
import {
  INVESTIGATE_VARIABLES,
  NO_RIDE_HEIGHT_NOTE,
  QUARTER_CAR_INPUT_FIELDS,
  variablesWithoutSolverInput,
} from "../lib/investigateExperiment";

describe("/investigate experiment variables", () => {
  it("offers no control the quarter-car solve cannot receive", () => {
    expect(variablesWithoutSolverInput()).toEqual([]);
  });

  it("sends every offered variable into a field the solver reads", () => {
    for (const v of INVESTIGATE_VARIABLES) {
      expect(QUARTER_CAR_INPUT_FIELDS).toContain(v.payloadField);
    }
  });

  it("does not offer a ride-height variable, and says why it is absent", () => {
    const labels = INVESTIGATE_VARIABLES.map((v) => v.label.toLowerCase());
    expect(labels.some((l) => l.includes("ride height"))).toBe(false);
    expect(NO_RIDE_HEIGHT_NOTE.toLowerCase()).toContain("no ride-height input");
  });
});
