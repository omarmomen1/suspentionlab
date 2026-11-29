// Parsing and sample for the /tire-load page. The curve drawn is the caller's own data;
// capacity and loss values come from the load-sensitivity service. Nothing is modelled here.
export type TireForm = { source: string; kind: string; curve: string; staticLoad: string; transfers: string };
export type TireRow = {
  load_transfer_n: number; status: string;
  inner_mu?: number; outer_mu?: number; axle_capacity_n?: number;
  capacity_if_load_insensitive_n?: number; capacity_loss_pct?: number;
};
export type TireResult = {
  label: string; status: string; static_mu?: number; axle_note?: string; rows: TireRow[];
  model: string; lap_time_effect?: string;
};
export const TIRE_KINDS = ["TIRE_TEST", "PUBLISHED", "USER_SUPPLIED"];
export const EMPTY_TIRE: TireForm = { source: "", kind: "USER_SUPPLIED", curve: "", staticLoad: "", transfers: "" };

// Made-up falling mu(Fz), only to show the screen. Not a tyre.
export const SAMPLE_TIRE: TireForm = {
  source: "illustrative sample, not a real tyre", kind: "USER_SUPPLIED",
  curve: "1000, 1.90\n2000, 1.80\n3000, 1.70\n4000, 1.61\n5000, 1.53\n6000, 1.46",
  staticLoad: "3500", transfers: "0, 250, 500, 750, 1000, 1500",
};

const nums = (label: string, s: string): number[] => {
  const v = s.split(/[\s,;]+/).filter(Boolean).map(Number);
  if (v.length === 0 || v.some((n) => !Number.isFinite(n))) throw new Error(`${label} must be numbers separated by commas.`);
  return v;
};

export function parseTire(f: TireForm) {
  const lines = f.curve.split("\n").map((l) => l.trim()).filter(Boolean);
  if (lines.length < 2) throw new Error("The curve needs at least two lines of: load in N, mu.");
  const curve = lines.map((l, i) => {
    const r = nums(`Curve line ${i + 1}`, l);
    if (r.length !== 2) throw new Error(`Curve line ${i + 1} needs exactly load in N and mu.`);
    return { fz_n: r[0], mu: r[1] };
  });
  for (let i = 1; i < curve.length; i++) if (curve[i].fz_n <= curve[i - 1].fz_n) throw new Error("Curve loads must increase line by line.");
  const staticArr = nums("Static wheel load", f.staticLoad);
  if (staticArr.length !== 1) throw new Error("Static wheel load is one number in N.");
  return {
    curve,
    request: { source: f.source.trim(), source_kind: f.kind, curve, static_wheel_load_n: staticArr[0], load_transfers_n: nums("Load transfers", f.transfers) },
  };
}
