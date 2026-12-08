/**
 * lib/modelComparisonSolveKey.ts
 *
 * One model-comparison solve per input set.
 *
 * /correlation calls POST /api/v1/telemetry/compare-model, which runs the forward
 * model (quarter car, half car, full car, handling or lap sim, depending on the
 * selection) and takes seconds. The page used to run it twice for one dataset:
 * applying a CSV called the endpoint directly and the effect watching
 * parsedTelemetry called it again, and a third time whenever the vehicle record
 * changed identity. Same inputs, same numbers on screen, two integrations.
 *
 * The key below is the identity of a solve input set. A caller keeps the key it last
 * solved and skips the work when the next key matches. It is built from the values
 * that change the answer (the model, the dataset, the car), not from object
 * identity, so a re-render that hands over an equal copy of the same telemetry does
 * not solve again.
 */

export interface ModelComparisonSolveInputs {
  modelType: string;
  /** Parsed telemetry channels, or null before a dataset is loaded. */
  telemetry: Record<string, number[]> | null | undefined;
  /** Bumped once per applied dataset, so loading the same file again solves again. */
  datasetSequence: number;
  /** The workspace vehicle, which parameterises the model. */
  vehicle:
    | {
        id?: string;
        name?: string;
        mass_kg?: number;
        wheelbase_m?: number;
        track_width_m?: number;
        cg_height_m?: number;
      }
    | null
    | undefined;
}

/**
 * The identity of a solve input set, or null when there is nothing to solve yet.
 *
 * Null means there is no telemetry with a usable time axis, or no vehicle. A caller
 * must not call the endpoint on null.
 */
export function modelComparisonSolveKey(inputs: ModelComparisonSolveInputs): string | null {
  const { modelType, telemetry, datasetSequence, vehicle } = inputs;
  const time = telemetry?.time;
  if (!time || time.length < 2) return null;
  if (!vehicle) return null;
  const part = (value: string | number | undefined) => (value === undefined ? "-" : String(value));
  return [
    `model:${modelType}`,
    `dataset:${datasetSequence}`,
    `samples:${time.length}`,
    `vehicle:${part(vehicle.id ?? vehicle.name)}`,
    `mass:${part(vehicle.mass_kg)}`,
    `wheelbase:${part(vehicle.wheelbase_m)}`,
    `track:${part(vehicle.track_width_m)}`,
    `cg:${part(vehicle.cg_height_m)}`,
  ].join("|");
}

/** True when a solve is needed: the inputs are ready and differ from the last solve. */
export function isNewSolve(lastSolvedKey: string | null, nextKey: string | null): boolean {
  return nextKey !== null && nextKey !== lastSolvedKey;
}
