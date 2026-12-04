/**
 * lib/halfCarHop.ts
 *
 * How the half car's two wheel-hop frequencies are named.
 *
 * The half car is the pitch plane, and its two hop modes are a front mode and a
 * rear mode only when the mode shapes favour one axle. On a symmetric car (CG
 * at mid wheelbase, equal spring, damper and tire rates) both axles move in both
 * modes: they are the in-phase and out-of-phase combinations, and a front/rear
 * label would be invented. The backend says which case it is in
 * `hop_label_split`, and this module turns that into the rows a page shows.
 *
 * A hop at 0 Hz does not exist, so an unresolved value is left out rather than
 * printed as 0.00.
 */

export interface HopMode {
  f_hz: number;
  character: string;
  front_share: number;
  rear_share: number;
}

export interface HopSource {
  f_n_uf?: number;
  f_n_ur?: number;
  hop_label_split?: string;
  hop_modes?: HopMode[];
}

export interface HopRow {
  label: string;
  value: string;
  unit: string;
}

const PHASE_LABEL: Record<string, string> = {
  in_phase: "Hop mode, in phase",
  out_of_phase: "Hop mode, out of phase",
};

const PHASE_LABEL_SHORT: Record<string, string> = {
  in_phase: "Hop, in phase",
  out_of_phase: "Hop, out of phase",
};

const usable = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v) && v > 0;

/**
 * The hop rows for a half-car result.
 *
 * `short` gives the compact labels the eigenvalue panel uses; the default
 * labels match the cockpit rows.
 */
export function hopRows(result: HopSource | null | undefined, options: { short?: boolean } = {}): HopRow[] {
  if (!result) return [];
  const short = options.short === true;

  if (result.hop_label_split === "phase") {
    const modes = Array.isArray(result.hop_modes) ? result.hop_modes.filter((m) => usable(m?.f_hz)) : [];
    const labels = short ? PHASE_LABEL_SHORT : PHASE_LABEL;
    return modes.map((m) => ({
      label: labels[m.character] ?? (short ? "Hop mode" : "Wheel-hop frequency"),
      value: m.f_hz.toFixed(2),
      unit: "Hz",
    }));
  }

  const rows: HopRow[] = [];
  if (usable(result.f_n_uf)) {
    rows.push({ label: short ? "Front hop" : "Front wheel-hop frequency", value: result.f_n_uf.toFixed(2), unit: "Hz" });
  }
  if (usable(result.f_n_ur)) {
    rows.push({ label: short ? "Rear hop" : "Rear wheel-hop frequency", value: result.f_n_ur.toFixed(2), unit: "Hz" });
  }
  return rows;
}
