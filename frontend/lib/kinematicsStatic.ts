/**
 * lib/kinematicsStatic.ts
 *
 * Static alignment (spindle camber and toe) for /kinematics.
 *
 * Hardpoint coordinates do not determine it, so the solver takes it as an
 * explicit input (routes/kinematics_routes.py HardpointSetInput). The page used
 * to look it up from the SELECTED PRESET NAME on every call. Editing any
 * hardpoint flipped the name to "custom", which has no entry, so the GT3
 * presets' -1.2 deg quietly became 0.0 deg and every absolute camber on the
 * page moved by 1.2 deg. The compare call sent no alignment at all.
 *
 * Now the alignment is page state. A preset sets it, a hardpoint edit keeps it,
 * and every solver call that can carry it sends it.
 */

export interface StaticAlignment {
  camber_deg: number;
  toe_deg: number;
}

export const ZERO_ALIGNMENT: StaticAlignment = { camber_deg: 0, toe_deg: 0 };

export function alignmentOfPreset(
  p: { static_camber_deg?: number; static_toe_deg?: number } | undefined,
): StaticAlignment {
  return { camber_deg: p?.static_camber_deg ?? 0.0, toe_deg: p?.static_toe_deg ?? 0.0 };
}

/** Hardpoints plus the alignment fields the solver reads, for solve, MR field and compare. */
export function withStaticAlignment<T extends object>(
  hardpoints: T,
  a: StaticAlignment,
): T & { static_camber_deg: number; static_toe_deg: number } {
  return { ...hardpoints, static_camber_deg: a.camber_deg, static_toe_deg: a.toe_deg };
}

export function staticAlignmentText(a: StaticAlignment): string {
  const f = (v: number) => `${v >= 0 ? "+" : "-"}${Math.abs(v).toFixed(2)}`;
  return `camber ${f(a.camber_deg)} deg, toe ${f(a.toe_deg)} deg`;
}

/**
 * Said on the page next to the alignment. Hardpoint edits do not reset it, and
 * the sensitivity call cannot carry it (its route accepts only hardpoint
 * coordinate lists), so its baseline absolute camber is at 0 deg.
 */
export const STATIC_ALIGNMENT_NOTE =
  "Set by the preset and kept when you edit hardpoints. Solve and Compare use it. " +
  "Sensitivity cannot take it (its endpoint accepts hardpoint coordinates only), so its baseline absolute camber and toe are at 0 deg; its derivatives are unaffected.";
