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
      className="border-b border-hairline px-4 py-12 sm:px-6"
    >
      <div className="mx-auto max-w-[1280px] space-y-4">
        <div className="max-w-3xl space-y-2">
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-signal">One real car</p>
          <h2 id="measured-title" className="font-[var(--font-display)] text-2xl font-bold text-white sm:text-3xl">
            A 1998 Civic, and what the engine gets right and wrong about it
          </h2>
        </div>

        {/* The passes, in one line: the figures are here, the prose that used to surround them is
            not. Every number that was on this panel before is still on it. */}
        <p className="text-xs leading-relaxed text-gray-300" data-testid="measured-passes-line">
          <span className="mr-2 rounded border border-signal/40 px-1.5 py-0.5 font-mono text-xs text-signal">REPRODUCES</span>
          Measured: <span className="v2-num text-gray-100">{THE_CAR.measuredInputs}</span> on{" "}
          <span className="v2-num text-gray-100">{THE_CAR.build}</span> — {THE_CAR.classStatement}{" "}
          The only two rows that read as a check:{" "}
          {EVIDENCE_ROWS.map((row, i) => (
            <span key={row.id}>
              {i > 0 ? " · " : ""}
              {row.quantity} <span className="v2-num text-gray-100">{row.model}</span> against{" "}
              <span className="v2-num text-gray-100">{row.reference}</span> (
              <span className="v2-num">{row.difference}</span>, {row.referenceKind.toLowerCase()})
            </span>
          ))}
          . Three wiring guards — {WIRING_GUARDS.map((g) => g.quantity).join(", ")} — come out at
          exactly <span className="v2-num">0.00%</span> by construction, which proves the measured
          inputs reach the right place and nothing more.
        </p>

        {/* What it gets wrong. These keep their own words: this is the point of the block. */}
        <div className="rounded border border-hairline bg-panel">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-hairline text-xs uppercase tracking-[0.12em] text-gray-400">
                <th scope="col" className="p-2 font-semibold">What the engine gets wrong</th>
                <th scope="col" className="w-28 p-2 font-semibold">Status</th>
              </tr>
            </thead>
            <tbody>
              {WRONG_ITEMS.map((item) => (
                <tr
                  key={item.id}
                  data-testid={`wrong-item-${item.id}`}
                  className="border-b border-hairline align-top last:border-b-0"
                >
                  <td className="p-2">
                    <p className="font-semibold text-white">{item.title}</p>
                    <p className="mt-1 leading-relaxed text-gray-400">{item.detail}</p>
                  </td>
                  <td className="p-2"><StatusChip status={item.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <p className="text-xs leading-relaxed text-gray-500">
          Not testable with data we may use: {NOT_TESTABLE.join("; ")}. The harness marks each of
          these NOT TESTABLE and prints the reason rather than leaving a green tick where nothing was
          checked. Reproduce the rows with{" "}
          <code className="rounded border border-hairline bg-carbon px-1.5 py-0.5 font-mono text-xs text-gray-300 [overflow-wrap:anywhere]">
            {THE_CAR.command}
          </code>
          . These are a snapshot: produced on that commit, and no build since has re-run them.
        </p>
      </div>
    </section>
  );
}
