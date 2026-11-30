// Pure helpers for the stint page: request building and chart series from the API result.
// No lap-time physics lives here; every number plotted comes from the service response.
export type Compound = { name: string; deg: string; low: string; high: string; source: string; kind: string };
export type StintForm = {
  laps: string; baseLap: string; startFuel: string; burn: string; fuelSPerKg: string; pitLoss: string;
  fuelSource: string; fuelKind: string; compounds: Compound[];
};
export type LapRow = { lap: number; fuel_kg: number; lap_s: number; lap_s_low?: number; lap_s_high?: number };
export type Curve = { compound: string; label: string; no_stop_total_s: number; fastest_lap_s: number; laps: LapRow[] };
export type StintResult = {
  curves: Curve[];
  best_no_stop: { compound: string; total_s: number };
  best_one_stop: { stop_after_lap: number; first_compound: string; second_compound: string; total_s: number; gain_vs_best_no_stop_s: number; stops_worth_it: boolean };
  fuel_label: string; note: string;
};

export const KINDS = ["LOGGED", "MEASURED", "PUBLISHED", "USER_SUPPLIED", "SPEC_HYPOTHESIS"];

// Illustrative only. Labelled as a hypothesis everywhere it is used.
export const SAMPLE_FORM: StintForm = {
  laps: "30", baseLap: "92.0", startFuel: "60", burn: "1.8", fuelSPerKg: "0.035", pitLoss: "22",
  fuelSource: "illustrative sample, not from a car", fuelKind: "SPEC_HYPOTHESIS",
  compounds: [
    { name: "Soft", deg: "0.090", low: "0.070", high: "0.115", source: "illustrative sample, not from a car", kind: "SPEC_HYPOTHESIS" },
    { name: "Medium", deg: "0.045", low: "0.035", high: "0.060", source: "illustrative sample, not from a car", kind: "SPEC_HYPOTHESIS" },
  ],
};
export const EMPTY_FORM: StintForm = {
  laps: "", baseLap: "", startFuel: "", burn: "", fuelSPerKg: "", pitLoss: "",
  fuelSource: "", fuelKind: "USER_SUPPLIED",
  compounds: [{ name: "", deg: "", low: "", high: "", source: "", kind: "USER_SUPPLIED" }],
};

const num = (label: string, v: string): number => {
  const n = Number(v);
  if (v.trim() === "" || !Number.isFinite(n)) throw new Error(`${label} must be a number.`);
  return n;
};

export function buildRequest(f: StintForm) {
  const scalars = {
    laps: Math.round(num("Laps", f.laps)), base_lap_s: num("Base lap", f.baseLap), start_fuel_kg: num("Start fuel", f.startFuel),
    burn_kg_per_lap: num("Burn per lap", f.burn), fuel_s_per_kg: num("Fuel effect", f.fuelSPerKg),
    fuel_source: f.fuelSource.trim(), fuel_source_kind: f.fuelKind, pit_loss_s: num("Pit loss", f.pitLoss),
  };
  const compounds = f.compounds.map((c, i) => {
    if (!c.name.trim()) throw new Error(`Compound ${i + 1} needs a name.`);
    const out: Record<string, unknown> = {
      name: c.name.trim(), deg_s_per_lap: num(`${c.name} degradation`, c.deg), source: c.source.trim(), source_kind: c.kind,
    };
    if (c.low.trim() !== "" || c.high.trim() !== "") {
      out.deg_s_per_lap_low = num(`${c.name} low degradation`, c.low);
      out.deg_s_per_lap_high = num(`${c.name} high degradation`, c.high);
    }
    return out;
  });
  return { ...scalars, compounds };
}

/** Running total of the service's own lap times (a sum, nothing modelled). */
export function cumulative(curve: Curve): number[] {
  let t = 0;
  return curve.laps.map((r) => (t += r.lap_s));
}

export const mmss = (s: number) => `${Math.floor(s / 60)}:${(s % 60).toFixed(3).padStart(6, "0")}`;
