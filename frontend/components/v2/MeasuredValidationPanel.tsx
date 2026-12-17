/**
 * MeasuredValidationPanel — the landing page's measured-data block.
 *
 * Three statements about one car: what it is, what the engine reproduces about it, and what the
 * engine gets wrong about it. It is not a tick list and there is no total at the bottom.
 *
 * The two evidence rows are the only rows that read as a check, and both of their references are
 * closed forms built on measured inputs rather than measured numbers. The three zero-delta rows
 * sit in their own smaller block, labelled as wiring guards, because a row that comes out at
 * exactly zero proves the inputs reach the right place and nothing more.
 */

import React from "react";
import {
  EVIDENCE_ROWS,
  NOT_TESTABLE,
  THE_CAR,
  WIRING_GUARDS,
  WRONG_ITEMS,
  type EvidenceRow,
} from "../../lib/validation/measuredValidation";

const STATUS_STYLE: Record<string, string> = {
  REPRODUCES: "border-signal/50 bg-black/30 text-signal",
  DEFECT: "border-fault/60 bg-fault/10 text-fault",
  CANNOT_RUN: "border-slate-500/60 bg-transparent text-slate-200 border-dashed",
  PARTIAL: "border-slate-500/60 bg-transparent text-slate-200 border-dashed",
};

function StatusChip({ status, label }: { status: string; label?: string }) {
  return (
    <span
      data-testid={`evidence-status-${status}`}
      className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded border px-2 py-0.5 text-xs font-bold uppercase tracking-wider ${STATUS_STYLE[status] ?? STATUS_STYLE.PARTIAL}`}
    >
      <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-current" />
      {label ?? status.replace("_", " ")}
    </span>
  );
}

/**
 * Narrow screens get a stacked card instead of the table. The table needs about 760px before its
 * columns stop fitting, so it only appears from lg up; below that each row keeps the same reading
 * order (name, verdict, description, then reference, model and difference) at full width.
 */
function EvidenceCard({ row }: { row: EvidenceRow }) {
  return (
    <article
      data-testid={`evidence-card-${row.id}`}
      className="border-b border-hairline p-3 last:border-b-0 lg:hidden"
    >
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm font-semibold text-white">{row.quantity}</p>
        <StatusChip status={row.status} label="Reproduces" />
      </div>
      <p className="mt-1.5 text-xs leading-relaxed text-gray-400">{row.note}</p>
      <div className="mt-3 grid grid-cols-[6rem_minmax(0,1fr)] items-baseline gap-x-3 gap-y-1.5">
        <p className="text-xs uppercase tracking-[0.1em] text-gray-500">Reference</p>
        <p className="v2-num text-sm text-gray-100">{row.reference}</p>
        <p className="col-span-2 mt-0.5 w-fit max-w-full rounded border border-measured/40 px-1.5 py-0.5 text-xs font-semibold uppercase leading-tight tracking-[0.12em] text-measured">
          {row.referenceKind}
        </p>
        <p className="text-xs uppercase tracking-[0.1em] text-gray-500">Model</p>
        <p className="v2-num text-sm text-gray-100">{row.model}</p>
        <p className="text-xs uppercase tracking-[0.1em] text-gray-500">Difference</p>
        <p className="v2-num text-sm font-semibold text-gray-200">{row.difference}</p>
      </div>
    </article>
  );
}

function EvidenceTableRow({ row }: { row: EvidenceRow }) {
  return (
    <tr data-testid={`evidence-row-${row.id}`} className="border-b border-hairline align-top last:border-b-0">
      <td className="p-3">
        <p className="text-sm font-semibold text-white">{row.quantity}</p>
        <p className="mt-1 max-w-[52ch] text-xs leading-relaxed text-gray-400">{row.note}</p>
      </td>
      <td className="whitespace-nowrap p-3">
        <span className="v2-num text-sm text-gray-100">{row.reference}</span>
        <span className="mt-1 block w-fit rounded border border-measured/40 px-1.5 py-0.5 text-xs font-semibold uppercase tracking-[0.12em] text-measured">
          {row.referenceKind}
        </span>
      </td>
      <td className="whitespace-nowrap p-3 v2-num text-sm text-gray-100">{row.model}</td>
      <td className="whitespace-nowrap p-3 v2-num text-sm font-semibold text-gray-200">{row.difference}</td>
      <td className="p-3">
        <StatusChip status={row.status} label="Reproduces" />
      </td>
    </tr>
  );
}

export default function MeasuredValidationPanel() {
  return (
    <section
      id="measured"
      data-testid="measured-validation-panel"
      aria-labelledby="measured-title"
      className="border-b border-hairline px-4 py-14 sm:px-6"
    >
      <div className="mx-auto max-w-[1280px] space-y-8">
        <div className="max-w-3xl space-y-3">
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-signal">One real car</p>
          <h2 id="measured-title" className="font-[var(--font-display)] text-2xl font-bold text-white sm:text-3xl">
            A 1998 Civic, and what the engine gets right and wrong about it
          </h2>
          <p className="text-sm leading-relaxed text-gray-400">
            Everything below is static measurement of one car. What it is, what the engine
            reproduces about it, and what the engine gets wrong about it. Two rows carry evidence
            and they are named as such; three rows come out at exactly zero and are called what
            they are; the failures are on the page with their cause. There is no total at the
            bottom, because adding those kinds of evidence together is how a table stops meaning
            anything.
          </p>
        </div>

        {/* 1. The car */}
        <div className="rounded border border-hairline bg-panel p-5">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h3 className="text-sm font-semibold text-white">{THE_CAR.name}</h3>
            <p className="text-xs uppercase tracking-[0.14em] text-gray-500">{THE_CAR.source}</p>
          </div>
          <p className="mt-3 text-xs leading-relaxed text-gray-400">
            Measured: <span className="v2-num text-gray-200">{THE_CAR.measuredInputs}</span>.
          </p>
          <p className="mt-2 text-xs leading-relaxed text-gray-400">{THE_CAR.classStatement}</p>
          <p className="mt-2 text-xs leading-relaxed text-gray-400">{THE_CAR.assumptionNote}</p>
          <p className="mt-3 text-xs leading-relaxed text-gray-400">
            Reproduce it:{" "}
            <code className="rounded border border-hairline bg-carbon px-1.5 py-0.5 font-mono text-xs text-gray-200 [overflow-wrap:anywhere]">
              {THE_CAR.command}
            </code>{" "}
            on <span className="v2-num text-gray-200">{THE_CAR.build}</span>. These rows are a snapshot:
            they were produced on that commit and no build since has re-run them.
          </p>
        </div>

        {/* 2. What the engine reproduces */}
        <div className="space-y-3">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h3 className="text-sm font-semibold text-white">What the engine reproduces about it</h3>
            <p className="text-xs uppercase tracking-[0.14em] text-gray-500">
              The only two rows that read as a check
            </p>
          </div>
          <div className="rounded border border-hairline bg-panel">
            {/* Narrow: one stacked card per row, same reading order, no horizontal scroll. */}
            <div className="lg:hidden">
              {EVIDENCE_ROWS.map((row) => (
                <EvidenceCard key={row.id} row={row} />
              ))}
            </div>
            {/* From lg up the columns fit, so the rows read as a table. */}
            <div className="hidden overflow-x-auto lg:block">
            <table className="w-full min-w-[760px] text-left text-xs">
              <thead>
                <tr className="border-b border-hairline text-xs uppercase tracking-[0.12em] text-gray-400">
                  <th scope="col" className="p-3 font-semibold">Checked</th>
                  <th scope="col" className="p-3 font-semibold">Reference</th>
                  <th scope="col" className="p-3 font-semibold">Model</th>
                  <th scope="col" className="p-3 font-semibold">Difference</th>
                  <th scope="col" className="p-3 font-semibold">Verdict</th>
                </tr>
              </thead>
              <tbody>
                {EVIDENCE_ROWS.map((row) => (
                  <EvidenceTableRow key={row.id} row={row} />
                ))}
              </tbody>
            </table>
            </div>
          </div>
        </div>

        {/* 3. Wiring guards */}
        <div className="space-y-3">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h3 className="text-sm font-semibold text-white">Wiring guards</h3>
            <p className="text-xs uppercase tracking-[0.14em] text-gray-500">Exactly zero, by construction</p>
          </div>
          <div className="rounded border border-hairline bg-carbon p-4">
            <p className="text-xs leading-relaxed text-gray-400">
              These three come out at exactly zero, not near zero, because the engine and the
              reference are computed from the same numbers. They prove the measured inputs reach
              the right place and nothing more, so they are not counted with the rows above.
            </p>
            <ul className="mt-3 divide-y divide-hairline">
              {WIRING_GUARDS.map((guard) => (
                <li
                  key={guard.id}
                  data-testid={`wiring-guard-${guard.id}`}
                  className="py-2 first:pt-0 last:pb-0 lg:flex lg:flex-wrap lg:items-baseline lg:justify-between lg:gap-2"
                >
                  <span className="text-xs text-gray-300">{guard.quantity}</span>
                  {/* Narrow: the three values get their own labelled lines instead of one squeezed line. */}
                  <span className="mt-1.5 grid grid-cols-[6rem_minmax(0,1fr)] items-baseline gap-x-3 gap-y-1 lg:hidden">
                    <span className="text-xs uppercase tracking-[0.1em] text-gray-500">Reference</span>
                    <span className="v2-num text-xs text-gray-300">{guard.reference}</span>
                    <span className="text-xs uppercase tracking-[0.1em] text-gray-500">Model</span>
                    <span className="v2-num text-xs text-gray-300">{guard.model}</span>
                    <span className="text-xs uppercase tracking-[0.1em] text-gray-500">Difference</span>
                    <span className="v2-num text-xs text-gray-300">0.00%</span>
                  </span>
                  <span className="v2-num hidden text-xs text-gray-400 lg:inline">
                    {guard.reference} → {guard.model} <span className="text-gray-500">0.00%</span>
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </div>

        {/* 4. What the engine gets wrong */}
        <div className="space-y-3">
          <h3 className="text-sm font-semibold text-white">What the engine gets wrong about it</h3>
          <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-3">
            {WRONG_ITEMS.map((item) => (
              <article
                key={item.id}
                data-testid={`wrong-item-${item.id}`}
                className={`rounded border bg-panel p-4 ${
                  item.status === "DEFECT" ? "border-fault/40" : "border-hairline"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <h4 className="text-sm font-semibold text-white">{item.title}</h4>
                  <StatusChip status={item.status} />
                </div>
                <p className="mt-2 text-xs leading-relaxed text-gray-400">{item.detail}</p>
              </article>
            ))}
          </div>
        </div>

        {/* 5. Not testable */}
        <div className="rounded border border-hairline bg-panel p-4">
          <h3 className="text-xs font-semibold uppercase tracking-[0.16em] text-gray-300">
            Not testable with data we may use
          </h3>
          <ul className="mt-2 grid grid-cols-1 gap-x-6 sm:grid-cols-2">
            {NOT_TESTABLE.map((item) => (
              <li key={item} className="border-t border-hairline py-1 text-xs text-gray-400 first:border-t-0">
                {item}
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs leading-relaxed text-gray-500">
            The harness marks each of these NOT TESTABLE and prints the reason, rather than leaving
            a green tick where nothing was checked.
          </p>
        </div>
      </div>
    </section>
  );
}
