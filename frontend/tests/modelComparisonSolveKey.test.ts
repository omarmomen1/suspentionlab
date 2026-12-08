import { describe, it, expect } from "vitest";
import {
  modelComparisonSolveKey,
  isNewSolve,
  type ModelComparisonSolveInputs,
} from "../lib/modelComparisonSolveKey";

const vehicle = {
  id: "veh-1",
  name: "FS EV",
  mass_kg: 280,
  wheelbase_m: 1.6,
  track_width_m: 1.2,
  cg_height_m: 0.3,
};

const telemetry = { time: [0, 0.01, 0.02], vert_g: [0, 1, 0] };

function inputs(overrides: Partial<ModelComparisonSolveInputs> = {}): ModelComparisonSolveInputs {
  return { modelType: "quarter_car", telemetry, datasetSequence: 1, vehicle, ...overrides };
}

describe("model comparison solve key", () => {
  it("is null before a dataset is loaded", () => {
    expect(modelComparisonSolveKey(inputs({ telemetry: null }))).toBeNull();
    expect(modelComparisonSolveKey(inputs({ telemetry: undefined }))).toBeNull();
  });

  it("is null when the time axis cannot be correlated", () => {
    expect(modelComparisonSolveKey(inputs({ telemetry: {} }))).toBeNull();
    expect(modelComparisonSolveKey(inputs({ telemetry: { time: [0] } }))).toBeNull();
  });

  it("is null until the vehicle is known", () => {
    expect(modelComparisonSolveKey(inputs({ vehicle: null }))).toBeNull();
    expect(modelComparisonSolveKey(inputs({ vehicle: undefined }))).toBeNull();
  });

  it("gives one key for one dataset, however many times the page hands it over", () => {
    const first = modelComparisonSolveKey(inputs());
    const second = modelComparisonSolveKey(inputs({ telemetry: { ...telemetry } }));
    expect(first).not.toBeNull();
    expect(second).toBe(first);
  });

  it("solves again for a new dataset, a new model or a different car", () => {
    const base = modelComparisonSolveKey(inputs());
    expect(modelComparisonSolveKey(inputs({ datasetSequence: 2 }))).not.toBe(base);
    expect(modelComparisonSolveKey(inputs({ modelType: "lap_sim" }))).not.toBe(base);
    expect(modelComparisonSolveKey(inputs({ vehicle: { ...vehicle, mass_kg: 300 } }))).not.toBe(base);
    expect(modelComparisonSolveKey(inputs({ vehicle: { ...vehicle, wheelbase_m: 1.7 } }))).not.toBe(base);
    expect(modelComparisonSolveKey(inputs({ vehicle: { ...vehicle, track_width_m: 1.25 } }))).not.toBe(base);
    expect(modelComparisonSolveKey(inputs({ vehicle: { ...vehicle, cg_height_m: 0.28 } }))).not.toBe(base);
    expect(modelComparisonSolveKey(inputs({ vehicle: { ...vehicle, id: "veh-2" } }))).not.toBe(base);
  });

  it("does not solve when nothing is ready, or when the inputs are the ones it just solved", () => {
    const key = modelComparisonSolveKey(inputs());
    expect(isNewSolve(null, null)).toBe(false);
    expect(isNewSolve(null, key)).toBe(true);
    expect(isNewSolve(key, key)).toBe(false);
    expect(isNewSolve(key, modelComparisonSolveKey(inputs({ datasetSequence: 2 })))).toBe(true);
  });
});
