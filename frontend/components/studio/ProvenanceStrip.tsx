"use client";

/**
 * components/studio/ProvenanceStrip.tsx — one line under the page title that says what the
 * numbers on this page are checked against, and what they are not.
 *
 * It renders nothing for a page with no registry entry, so a page cannot borrow a claim it does
 * not have. The registry is lib/pageProvenance.json; the words come from there, not from this
 * component.
 */

import { getPageProvenance, VERDICT_LABEL, VERDICT_TONE } from "../../lib/pageProvenance";

export default function ProvenanceStrip({ pageId }: { pageId: string }) {
  const entry = getPageProvenance(pageId);
  if (!entry) return null;

  const gap = entry.gap;
  const hasDetail = entry.basis.length > 0 || entry.assumed.length > 0 || gap !== null || Boolean(entry.defect);

  return (
    <div data-testid="provenance-strip" className="mt-1 flex flex-wrap items-baseline gap-x-2 gap-y-1 text-xs leading-snug">
      <span
        data-testid="provenance-verdict"
        className={`shrink-0 rounded border px-1.5 py-px font-mono text-xs tracking-wide ${VERDICT_TONE[entry.verdict]}`}
      >
        {VERDICT_LABEL[entry.verdict]}
      </span>
      <span className="text-zinc-300">{entry.line}</span>
      {hasDetail ? (
        <details className="group inline-block">
          <summary className="cursor-pointer list-none text-zinc-500 hover:text-zinc-300">
            what backs this<span className="group-open:hidden"> ▾</span>
          </summary>
          <div className="mt-1 max-w-3xl space-y-1 rounded border border-hairline bg-carbon p-2 text-zinc-300">
            {entry.defect ? (
              <p data-testid="provenance-defect" className="text-amber-300">
                <span className="font-semibold">Known defect: </span>
                {entry.defect}
              </p>
            ) : null}
            {entry.basis.length > 0 ? (
              <div>
                <span className="font-semibold text-zinc-200">Checked against: </span>
                <ul className="mt-0.5 list-disc pl-4">
                  {entry.basis.map((b) => (
                    <li key={b}>{b}</li>
                  ))}
                </ul>
              </div>
            ) : null}
            {entry.assumed.length > 0 ? (
              <p>
                <span className="font-semibold text-zinc-200">Assumed, not measured: </span>
                {entry.assumed.join(", ")}
              </p>
            ) : null}
            {gap ? (
              <p>
                <span className="font-semibold text-zinc-200">This gap closes with: </span>
                {gap.data} <span className="text-zinc-400">({gap.where})</span>
              </p>
            ) : null}
          </div>
        </details>
      ) : null}
    </div>
  );
}
