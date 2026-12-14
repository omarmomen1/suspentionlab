"use client";

/**
 * components/sim/ProvenanceBadge.tsx — the badge that says where a number came from.
 *
 * The vocabulary is lib/numberProvenance.ts, mirrored from
 * apexsim/truth_registry.py. Render it only when the page knows the origin: a
 * number nobody can justify stays unlabelled rather than guessed.
 */

import { NumberProvenance, PROVENANCE_LABEL, PROVENANCE_TONE } from "../../lib/numberProvenance";

export default function ProvenanceBadge({
  provenance,
  reason,
  testId,
  className = "",
}: {
  provenance: NumberProvenance;
  reason?: string;
  testId?: string;
  className?: string;
}) {
  return (
    <span
      data-testid={testId}
      title={reason ? `${PROVENANCE_LABEL[provenance]}: ${reason}` : PROVENANCE_LABEL[provenance]}
      className={`inline-block rounded border px-1 py-px align-middle font-mono text-xs tracking-wide ${PROVENANCE_TONE[provenance]} ${className}`}
    >
      {PROVENANCE_LABEL[provenance]}
    </span>
  );
}
