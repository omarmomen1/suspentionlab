/**
 * What the History list prints for a saved handling run.
 *
 * The list used to print `roll_dist` raw: a run at 0.545984622742155 came back as
 * "54.5984622742155%" in a 340 px panel, where it ran through the next two values and
 * under the row's buttons. Every other surface in the app shows that number as 54.6%
 * (app/handling/page.tsx, the roll-distribution card), so the list prints it the same way.
 *
 * Speed is left exactly as the run recorded it: it is the number the user typed, and
 * "84.5 km/h" needs no rounding to be read.
 */
export interface HandlingHistoryParams {
  v_init_kph: number;
  roll_dist: number;
  maneuver_type: string;
}

export function handlingHistoryParams(p: Record<string, any>): [string, string][] {
  return [
    ["Speed", `${Number(p.v_init_kph)} km/h`],
    ["RollDist", `${(Number(p.roll_dist) * 100).toFixed(1)}%`],
    ["Maneuver", String(p.maneuver_type)],
  ];
}
