/**
 * The compare panel's view of a kinematics A/B comparison.
 *
 * The backend (`physics/kinematics.py:2240-2258` and `:2548-2565`) returns
 *   hardpoint_deltas: a LIST of the hardpoints that moved 0.05 mm or more, each
 *     { hardpoint, setup_a, setup_b, delta_x_mm, delta_y_mm, delta_z_mm, magnitude_mm }
 *   provenance: { run_id, geometry_hash_a, geometry_hash_b, sweep_range_mm: [min, max],
 *                 step_count, step_size_mm, solver_backend, solver_version, timestamp, ... }
 * The panel used to read a record keyed by hardpoint name with `delta_xyz`, `distance_mm`
 * and `description`, and top-level `comparison_id` / `timestamp` / `geometry_hash_a` /
 * `provenance.z_min_mm` / `n_steps` / `backend_a` / `backend_b`. None of those exist, so the
 * Hardpoint tab threw on the first real delta and the Provenance tab showed blanks.
 *
 * These helpers read the payload the backend actually sends. They also accept the old
 * record shape, so a cached or older response still renders instead of crashing.
 */

export interface HardpointDeltaRow {
  hardpoint: string;
  deltaX: number;
  deltaY: number;
  deltaZ: number;
  magnitude: number;
}

type AnyRec = Record<string, any>;

const num = (v: unknown, fallback = 0): number => (typeof v === "number" && Number.isFinite(v) ? v : fallback);

function rowFromRecord(hardpoint: string, d: AnyRec): HardpointDeltaRow {
  const xyz = Array.isArray(d.delta_xyz) ? d.delta_xyz : [];
  return {
    hardpoint: String(d.hardpoint ?? hardpoint),
    deltaX: num(d.delta_x_mm, num(xyz[0])),
    deltaY: num(d.delta_y_mm, num(xyz[1])),
    deltaZ: num(d.delta_z_mm, num(xyz[2])),
    magnitude: num(d.magnitude_mm, num(d.distance_mm, Math.hypot(num(xyz[0]), num(xyz[1]), num(xyz[2])))),
  };
}

/** Rows for the Hardpoint Deltas tab, from the list the backend sends (or the old record). */
export function hardpointDeltaRows(comparison: AnyRec | null | undefined): HardpointDeltaRow[] {
  const raw = comparison?.hardpoint_deltas;
  if (!raw) return [];
  if (Array.isArray(raw)) {
    return raw
      .filter((d): d is AnyRec => !!d && typeof d === "object")
      .map((d, i) => rowFromRecord(String(d.hardpoint ?? `#${i}`), d));
  }
  if (typeof raw === "object") {
    return Object.entries(raw as AnyRec).map(([k, d]) => rowFromRecord(k, (d ?? {}) as AnyRec));
  }
  return [];
}

export function hardpointDeltaCount(comparison: AnyRec | null | undefined): number {
  return hardpointDeltaRows(comparison).length;
}

/** Labelled provenance rows, read from the `provenance` object the backend sends. */
export function provenanceRows(comparison: AnyRec | null | undefined): { label: string; value: string }[] {
  const p: AnyRec = comparison?.provenance ?? {};
  const sweep = Array.isArray(p.sweep_range_mm) ? p.sweep_range_mm : [];
  const range = sweep.length >= 2 ? `[${sweep[0]} mm, ${sweep[1]} mm]` : "not reported";
  const steps = typeof p.step_count === "number" ? `${p.step_count} monotonic points` : "not reported";
  const backend = typeof p.solver_backend === "string" ? p.solver_backend : "not reported";
  return [
    { label: "Comparison ID", value: String(p.run_id ?? comparison?.comparison_id ?? "not reported") },
    { label: "Timestamp", value: String(p.timestamp ?? comparison?.timestamp ?? "not reported") },
    { label: "Setup A Hash", value: String(p.geometry_hash_a ?? comparison?.geometry_hash_a ?? "not reported") },
    { label: "Setup B Hash", value: String(p.geometry_hash_b ?? comparison?.geometry_hash_b ?? "not reported") },
    { label: "Sweep Range", value: range },
    { label: "Evaluation Steps", value: steps },
    { label: "Solver backend", value: backend },
    { label: "Solver version", value: String(p.solver_version ?? "not reported") },
  ];
}
