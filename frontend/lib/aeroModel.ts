// Parsing and sample for the /aero page. The surface drawn is the caller's own grid;
// operating-point values come from the evaluate service. Nothing is modelled here.
export type AeroForm = {
  source: string; kind: string; front: string; rear: string; cl: string; cd: string; points: string; area: string;
};
export type AeroRow = {
  front_rh_mm: number; rear_rh_mm: number; status: "OK" | "OUT_OF_MAP";
  cl?: number; cd?: number; cl_over_cd?: number | null; dcl_per_mm_front?: number; dcl_per_mm_rear?: number;
  downforce_n?: number; drag_n?: number; note?: string;
};
export type AeroResult = { label: string; extrapolation: string; model: string; points: AeroRow[]; lap_time_effect: string };

export const AERO_KINDS = ["CFD", "WIND_TUNNEL", "PUBLISHED", "USER_SUPPLIED"];
export const EMPTY_AERO: AeroForm = { source: "", kind: "USER_SUPPLIED", front: "", rear: "", cl: "", cd: "", points: "", area: "1.70" };

// Made-up smooth surface, only to show the screen. Not a car, not a tunnel.
const SF = [20, 25, 30, 35, 40];
const SR = [40, 50, 60, 70, 80];
const grid = (f: (x: number, y: number) => number) => SF.map((x) => SR.map((y) => f(x, y).toFixed(3)).join(", ")).join("\n");
export const SAMPLE_AERO: AeroForm = {
  source: "illustrative sample, not from a car or a tunnel", kind: "USER_SUPPLIED",
  front: SF.join(", "), rear: SR.join(", "),
  cl: grid((x, y) => 3.2 - 0.018 * (x - 20) - 0.010 * (y - 40) - 0.00025 * (x - 30) ** 2),
  cd: grid((x, y) => 0.95 - 0.004 * (x - 20) - 0.002 * (y - 40)),
  points: "28, 55, 60\n36, 72, 60\n45, 60, 60",
  area: "1.70",
};

const nums = (label: string, s: string): number[] => {
  const v = s.split(/[\s,;]+/).filter(Boolean).map(Number);
  if (v.length === 0 || v.some((n) => !Number.isFinite(n))) throw new Error(`${label} must be numbers separated by commas.`);
  return v;
};
const rows = (label: string, s: string): number[][] => {
  const lines = s.split("\n").map((l) => l.trim()).filter(Boolean);
  if (lines.length === 0) throw new Error(`${label} is empty.`);
  return lines.map((l, i) => nums(`${label} row ${i + 1}`, l));
};

export function parseAero(f: AeroForm) {
  const front = nums("Front ride heights", f.front);
  const rear = nums("Rear ride heights", f.rear);
  const cl = rows("CL grid", f.cl);
  const cd = rows("CD grid", f.cd);
  // A speed with no reference area cannot become a force, so the area is what makes the
  // speed column in the operating points mean anything. It is sent whenever it is filled.
  const areaArr = f.area.trim() === "" ? [] : nums("Reference area", f.area);
  if (areaArr.length > 1) throw new Error("Reference area is one number in m2.");
  if (areaArr.length === 1 && areaArr[0] <= 0) throw new Error("Reference area must be above zero.");
  const points = rows("Operating points", f.points).map((r, i) => {
    if (r.length < 2) throw new Error(`Operating point ${i + 1} needs front and rear ride height.`);
    return { front_rh_mm: r[0], rear_rh_mm: r[1], ...(r[2] !== undefined ? { speed_mps: r[2] } : {}) };
  });
  return {
    form: { front, rear, cl, cd },
    request: { aero_map: { source: f.source.trim(), source_kind: f.kind, front_rh_mm: front, rear_rh_mm: rear, cl, cd }, points,
               ...(areaArr.length === 1 ? { reference_area_m2: areaArr[0] } : {}) },
  };
}
