"use client";

/**
 * components/sim/ParameterControls.tsx (P1-ARCH-02)
 * Shared collapsible section wrapper + debounced numeric parameter input.
 * Canonical version — previously duplicated across half-car, full-car,
 * handling, and quarter-car pages.
 */

import React, { useState, useEffect } from "react";
import { NumberProvenance } from "../../lib/numberProvenance";
import { formatInputNumber } from "../../lib/inputNumber";
import ProvenanceBadge from "./ProvenanceBadge";

export function ParamSection({ title, children, defaultOpen = true }: { title: string; children: React.ReactNode; defaultOpen?: boolean }) {
  const [isOpen, setIsOpen] = useState(defaultOpen);
  const sectionId = `param-sec-${title.toLowerCase().replace(/[^a-z0-9]/g, '-')}`;

  return (
    <div className="space-y-2">
      <button
        type="button"
        onClick={() => setIsOpen(!isOpen)}
        aria-expanded={isOpen}
        aria-controls={sectionId}
        className="w-full text-xs font-bold text-gray-400 uppercase tracking-[0.16em] pb-1.5 border-b border-[#1e1e1e] cursor-pointer hover:text-white transition-colors flex justify-between items-center text-left"
      >
        <span>{title}</span>
        <span aria-hidden="true" className="text-xs transform transition-transform duration-200" style={{ rotate: isOpen ? '0deg' : '-90deg' }}>▼</span>
      </button>
      <div id={sectionId} className={isOpen ? "space-y-2" : "hidden"}>
        {children}
      </div>
    </div>
  );
}

/**
 * True while the field shows a number the page has not taken yet.
 *
 * Exported so the rule is testable without a browser: the draft is compared against the
 * committed value exactly as the field renders it, because "250" and 250 are the same draft.
 */
export function parameterFieldIsPending(localVal: string, committed: number): boolean {
  const typed = localVal.trim();
  if (typed === "") return false;
  const parsed = Number(typed);
  if (!Number.isFinite(parsed)) return false;
  return parsed !== committed;
}

export function ParameterInput({
  label, val, unit, step = 1, min, onChange, hasError, hint, hintTitle, hintBelow = false,
  provenance, provenanceReason, onPreview
}: {
  label: string; val: number; unit: string;
  step?: number; min?: number; onChange: (v: number) => void;
  hasError?: boolean;
  /** Where this number came from. Omit when the page cannot say: an unlabelled
   *  number is honest, a guessed badge is not. Vocabulary is
   *  lib/numberProvenance.ts, mirrored from apexsim/truth_registry.py. */
  provenance?: NumberProvenance;
  /** The full sentence behind the badge, shown on hover. */
  provenanceReason?: string;
  /** Called with the number currently typed, before it is committed. Display only:
   *  a page uses it to keep derived numbers level with the field on screen, and must
   *  never let it reach a solver, because nothing has been asked to run yet. */
  onPreview?: (v: number) => void;
  /** One line under the label saying what the number physically is, when the
   *  unit alone cannot say it (two different quantities share a field name).
   *  Keep it short: the label column is narrow and a long hint wraps into the
   *  input beside it. hintTitle carries the full sentence as a tooltip. */
  hint?: string;
  hintTitle?: string;
  /** Put the hint on its own line under the whole row, full width, instead of
   *  in the label column. Use where the label column is too narrow to carry
   *  both without wrapping into a narrow gutter. */
  hintBelow?: boolean;
}) {
  const [localVal, setLocalVal] = useState(formatInputNumber(val));
  const id = label.toLowerCase().replace(/[^a-z0-9]+/g, '-');
  // A draft is on screen but not in the car. The field commits on blur or Enter, so between
  // the first keystroke and that commit the cockpit, the validation badge and Run all still
  // read the committed number: the reader is shown a value the run will not use. The field
  // says so while it is true, rather than leaving the reader to discover it in the request.
  const pending = parameterFieldIsPending(localVal, val);
  const pendingNoteId = `${id}-pending`;

  useEffect(() => {
    setLocalVal(formatInputNumber(val));
  }, [val]);

  const flush = (overrideVal?: number) => {
    const parsed = overrideVal !== undefined ? overrideVal : parseFloat(localVal);
    if (!isNaN(parsed)) {
      const clamped = min !== undefined ? Math.max(min, parsed) : parsed;
      if (clamped !== val) {
        onChange(clamped);
      }
      setLocalVal(clamped.toString());
    } else {
      setLocalVal(val.toString());
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      flush();
    } else if (e.key === "ArrowUp" || e.key === "ArrowDown") {
      e.preventDefault();
      const multiplier = e.shiftKey ? 10 : (e.ctrlKey || e.altKey || e.metaKey) ? 100 : 1;
      const delta = (e.key === "ArrowUp" ? 1 : -1) * step * multiplier;
      const current = parseFloat(localVal) || 0;
      const nextVal = current + delta;
      flush(nextVal);
    }
  };

  const row = (
    <div className="flex justify-between items-center gap-2">
      <label htmlFor={id} className="text-xs text-gray-400 flex-1 min-w-0 leading-tight cursor-pointer hover:text-gray-200 transition-colors">
        {label}
        {provenance && (
          <ProvenanceBadge
            provenance={provenance}
            reason={provenanceReason}
            testId={`provenance-${id}`}
            className="ml-1.5"
          />
        )}
        {hint && !hintBelow && (
          <span
            className="block text-xs font-normal leading-snug text-zinc-500"
            title={hintTitle ?? hint}
          >
            {hint}
          </span>
        )}
      </label>
      <div className="relative shrink-0">
        {/* Read out with the field while a draft is on screen, so the state is not carried by
            the amber alone. */}
        <span id={pendingNoteId} className="sr-only">
          Not applied yet. Press Enter or leave the field to apply it.
        </span>
        <input
          id={id}
          type="number"
          step={step}
          value={localVal}
          min={min}
          aria-invalid={hasError ? "true" : undefined}
          aria-describedby={pending ? pendingNoteId : undefined}
          data-pending={pending ? "true" : undefined}
          title={`${label}: ${val} ${unit} (↑/↓: ${step}, Shift+↑/↓: ${step * 10}, Ctrl+↑/↓: ${step * 100})${
            pending ? " - not applied yet: press Enter or leave the field" : ""
          }`}
          onChange={(e) => {
            setLocalVal(e.target.value);
            onPreview?.(parseFloat(e.target.value));
          }}
          onBlur={() => flush()}
          onKeyDown={handleKeyDown}
          className={`bg-[#0d0d0d] border text-xs rounded-lg px-2 py-1.5 text-white w-28 text-right pr-9 focus:outline-none transition-all ${
            hasError
              ? "border-red-500/50 focus:border-red-500 focus:ring-1 focus:ring-red-500/50 text-red-100"
              : pending
                ? "border-amber-400/70 focus:border-amber-400 focus:ring-1 focus:ring-amber-400/50"
                : "border-[#252525] focus:border-signal/60 focus:ring-1 focus:ring-signal/50"
          }`}
        />
        {pending && (
          <span
            aria-hidden="true"
            data-testid={`pending-${id}`}
            title="Not applied yet: press Enter or leave the field"
            className="absolute left-1.5 top-1/2 h-1.5 w-1.5 -translate-y-1/2 rounded-full bg-amber-400 pointer-events-none"
          />
        )}
        <span aria-hidden="true" className={`absolute right-2 top-1/2 -translate-y-1/2 text-xs pointer-events-none ${hasError ? "text-red-400" : pending ? "text-amber-300" : "text-zinc-400"}`}>
          {unit}
        </span>
      </div>
    </div>
  );

  if (!hintBelow) return row;

  return (
    <div>
      {row}
      {hint && (
        <p className="mt-0.5 text-xs leading-snug text-zinc-500" title={hintTitle ?? hint}>
          {hint}
        </p>
      )}
    </div>
  );
}
