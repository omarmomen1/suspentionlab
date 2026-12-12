/**
 * The six-stage decision chain, as one pure function.
 *
 * A stage reports its tier only once the workspace has reached it. Nothing has run on a cold
 * load, so the whole chain reads UNVALIDATED and no stage is marked active. The rule lived
 * inside the component, which meant nothing could assert it; here it can be asserted in both
 * directions - a cold context, and a context that has adopted a run it made itself.
 *
 * A run the reader merely viewed is not a run they made. `runLoaded` is the workspace's own
 * activeRunId and nothing else, so a share link that is not theirs cannot advance this chain.
 */

export type ChainTier =
  | "MEASURED"
  | "CALIBRATED"
  | "SIMULATED"
  | "PREDICTED"
  | "VALIDATED"
  | "APPROVED";

export interface ChainInputs {
  /** A telemetry session is loaded in the workspace, not a placeholder. */
  telemetryLoaded: boolean;
  /** A vehicle is selected, not "No vehicle selected". */
  vehicleLoaded: boolean;
  /** The workspace has a run of its own: simulation.activeRunId is set. */
  runLoaded: boolean;
  /** An optimization id exists for this workspace. */
  optimizationId: string | null | undefined;
  /** The measured-data gate says the validation stage can be claimed. */
  measuredBacked: boolean;
  /** The active decision has been approved. */
  approvedDecision: boolean;
  /** Tier for stage 05 once reached; defaults to the gated value. */
  validationTier?: string;
}

export interface ChainStage {
  num: string;
  name: string;
  desc: string;
  href: string;
  reached: boolean;
  tier: string;
  active: boolean;
  /** What the badge may claim: the tier only when the stage was reached. */
  badge: string;
}

const UNVALIDATED = "UNVALIDATED";

export function buildDecisionChain(inputs: ChainInputs): ChainStage[] {
  const validationTier =
    inputs.validationTier ?? (inputs.measuredBacked ? "VALIDATED" : UNVALIDATED);

  const stages = [
    { num: "01", name: "Telemetry", desc: "100 Hz MoTeC DAQ", href: "/digital-twin", reached: inputs.telemetryLoaded, tier: "MEASURED" },
    { num: "02", name: "Calibration", desc: "Parameter Identification", href: "/garage", reached: inputs.vehicleLoaded, tier: "CALIBRATED" },
    { num: "03", name: "Simulation", desc: "RK45 ODE Trajectory", href: "/quarter-car", reached: inputs.runLoaded, tier: "SIMULATED" },
    { num: "04", name: "Optimization", desc: "SLSQP Constrained", href: "/optimize", reached: Boolean(inputs.optimizationId), tier: "PREDICTED" },
    { num: "05", name: "Validation", desc: "V&V Evidence Suite", href: "/vnv", reached: inputs.measuredBacked, tier: validationTier },
    { num: "06", name: "Approval", desc: "HMAC Cryptographic Sign", href: "/setup-sensitivity", reached: inputs.approvedDecision, tier: "APPROVED" },
  ];

  // The active stage is the furthest one reached. Counting reached stages and highlighting that
  // index marks the wrong card whenever the reached stages are not a prefix (only a run loaded,
  // with no telemetry and no vehicle, would highlight 01 rather than 03).
  const lastReached = stages.reduce((last, stage, index) => (stage.reached ? index : last), -1);
  return stages.map((stage, index) => ({
    ...stage,
    active: index === lastReached,
    badge: stage.reached ? stage.tier : UNVALIDATED,
  }));
}
