// Parsing and sample for the /weekend page. Picks, trades and the per-garage-minute ranking come
// from the weekend-plan service. Nothing is estimated here.
export type WeekendForm = { outcomes: string; changes: string };
export type SetupRow = { setup: string; lap_s: number; trade_vs_pick_s: number; n_laps: number; label: string };
export type ObjectivePlan = { status: string; pick?: string; pick_label?: string; setups: SetupRow[] };
export type WeekendResult = {
  plan: Record<string, ObjectivePlan>;
  same_setup_quali_vs_race: { setup: string; quali_lap_s: number; race_lap_s: number }[];
  two_changes_per_garage_minute: { change: string; delta_lap_s: number; minutes: number; gain_s_per_garage_minute: number; confidence: string }[];
  note: string;
};
export const OBJECTIVE_NAMES: Record<string, string> = { quali: "Qualifying", race: "Race", wet: "Wet" };
export const EMPTY_WEEKEND: WeekendForm = { outcomes: "", changes: "" };

// Made-up numbers, only to show the screen. Not a car, not a track.
export const SAMPLE_WEEKEND: WeekendForm = {
  outcomes: [
    "Setup A | quali | 91.420 | 6 | LOGGED", "Setup B | quali | 91.280 | 4 | PREDICTION", "Setup C | quali | 91.610 | 5 | LOGGED",
    "Setup A | race | 92.310 | 22 | LOGGED", "Setup B | race | 92.450 | 0 | PREDICTION", "Setup C | race | 92.190 | 18 | LOGGED",
  ].join("\n"),
  changes: [
    "Rear wing +1 step | -0.060 | 6 | MEDIUM", "Front ride height -2 mm | -0.090 | 25 | LOW",
    "Rear ARB one softer | -0.045 | 8 | HIGH", "Full spring swap | -0.200 | 90 | LOW",
  ].join("\n"),
};

const cells = (label: string, line: string, n: number): string[] => {
  const c = line.split("|").map((x) => x.trim());
  if (c.length < n) throw new Error(`${label} needs ${n} parts separated by |.`);
  return c;
};
const num = (label: string, s: string): number => {
  const v = Number(s);
  if (s === "" || !Number.isFinite(v)) throw new Error(`${label} must be a number.`);
  return v;
};
const lines = (s: string) => s.split("\n").map((l) => l.trim()).filter(Boolean);

export function parseWeekend(f: WeekendForm) {
  const outcomes = lines(f.outcomes).map((l, i) => {
    const c = cells(`Outcome line ${i + 1}`, l, 4);
    const objective = c[1].toLowerCase();
    if (!(objective in OBJECTIVE_NAMES)) throw new Error(`Outcome line ${i + 1}: objective must be quali, race or wet.`);
    const lap = num(`Outcome line ${i + 1} lap time`, c[2]);
    if (lap <= 0) throw new Error(`Outcome line ${i + 1}: lap time must be above zero.`);
    const n = num(`Outcome line ${i + 1} lap count`, c[3]);
    if (!Number.isInteger(n) || n < 0) throw new Error(`Outcome line ${i + 1}: lap count must be a whole number, 0 or more.`);
    const source = (c[4] ?? "PREDICTION").toUpperCase();
    if (source !== "LOGGED" && source !== "PREDICTION") throw new Error(`Outcome line ${i + 1}: source must be LOGGED or PREDICTION.`);
    return { setup: c[0], objective, lap_s: lap, n_laps: n, source };
  });
  if (outcomes.length === 0) throw new Error("Add at least one outcome line: setup | objective | lap time | laps | source.");
  const changes = lines(f.changes).map((l, i) => {
    const c = cells(`Change line ${i + 1}`, l, 3);
    const minutes = num(`Change line ${i + 1} minutes`, c[2]);
    if (minutes <= 0) throw new Error(`Change line ${i + 1}: garage minutes must be above zero.`);
    return { change: c[0], delta_lap_s: num(`Change line ${i + 1} lap change`, c[1]), minutes, confidence: (c[3] ?? "LOW").toUpperCase() };
  });
  return { outcomes, changes };
}
