"use client";

import { referenceCardFor } from "../../lib/lapSimReference";

export interface ReferenceLapCardProps {
  /** The circuit the page is currently set to. */
  circuitId: string;
  /** True when the visitor is on a custom circuit, which has no published reference lap. */
  custom?: boolean;
  /** This run's lap, so the card can say what it is against the reference rather than beside it. */
  simulatedSeconds?: number | null;
}

/**
 * The published reference lap, with its source named on the card, and the note that says what
 * the simulated lap is not. The note sits in the same card as the number it qualifies, not at
 * the foot of the page, so the two are read together.
 */
export default function ReferenceLapCard({
  circuitId,
  custom = false,
  simulatedSeconds = null,
}: ReferenceLapCardProps) {
  const card = referenceCardFor(circuitId, custom, simulatedSeconds);

  return (
    <section data-testid="lap-sim-reference" className="rounded border border-hairline bg-panel">
      <header className="border-b border-hairline px-3 py-2">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-400">Reference lap</h2>
      </header>
      <div className="px-3 py-2">
        {card.hasReference ? (
          <>
            <p
              data-testid="lap-sim-reference-time"
              className="font-mono text-lg leading-none tabular-nums text-white"
            >
              {card.timeText}
            </p>
            <p data-testid="lap-sim-reference-label" className="mt-1 text-xs leading-snug text-gray-300">
              {card.label}
            </p>
            <p data-testid="lap-sim-reference-source" className="mt-0.5 text-xs leading-snug text-gray-500">
              Source: {card.source}
            </p>
          </>
        ) : (
          <p data-testid="lap-sim-reference-time" className="text-xs text-gray-400">
            {card.timeText}
          </p>
        )}
        {card.comparison && (
          <p
            data-testid="lap-sim-reference-comparison"
            className="mt-2 border-t border-hairline pt-2 text-xs leading-relaxed text-gray-300"
          >
            {card.comparison}
          </p>
        )}
        <p
          data-testid="lap-sim-reference-note"
          className="mt-2 border-t border-hairline pt-2 text-xs leading-relaxed text-gray-400"
        >
          {card.note}
        </p>
      </div>
    </section>
  );
}
