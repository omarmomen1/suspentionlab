"use client";

/**
 * The credit for the measured dataset behind a results surface.
 *
 * The wording is not written here. `scripts/validation/labels.py` owns it (SCOPE_LABEL,
 * SOURCE_LABEL, SHARE_ALIKE_NOTE) and `tests/test_dataset_attribution_parity.py` fails if
 * these constants drift from that file, so the two change together.
 *
 * CC BY-SA 4.0 asks that whoever reads numbers computed from the data can see the
 * attribution, so it renders next to the results rather than in a footer or a drawer.
 * It is one quiet block of text: not a panel, not a banner, no new colour.
 */
export const DATASET_SCOPE_LABEL = "METHOD VALIDATION ON A ROAD CAR, NOT GT3 VALIDATION";

export const DATASET_SOURCE_LABEL =
  "Data: Stanford 'Vehicle Dynamics Dataset for Highly Dynamic Automated Driving' " +
  "(Mori, Aggarwal, Broadbent, Kobayashi, Gerdes; DOI 10.25740/hh613qz0317), " +
  "CC BY-SA 4.0. Autonomous VW Golf at Thunderhill Raceway Park.";

export const DATASET_SHARE_ALIKE_NOTE =
  "CC BY-SA 4.0 share-alike: anything derived from this data and shared must carry the same licence " +
  "and credit the authors. Do not copy the data, or files derived from it, into this repository.";

export default function DatasetAttribution({ className = "" }: { className?: string }) {
  return (
    <div
      data-testid="dataset-attribution"
      aria-label="Measured data attribution"
      className={`mt-3 border-t border-white/10 pt-3 ${className}`.trim()}
    >
      <p className="text-xs font-semibold uppercase leading-snug tracking-[0.14em] text-zinc-400">
        {DATASET_SCOPE_LABEL}
      </p>
      <p className="mt-1 text-xs leading-relaxed text-gray-400">{DATASET_SOURCE_LABEL}</p>
    </div>
  );
}
