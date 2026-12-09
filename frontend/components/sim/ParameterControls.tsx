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

export function ParameterInput({
  label, val, unit, step = 1, min, onChange, hasError, hint, hintTitle, hintBelow = false,
  provenance, provenanceReason, onPreview, unset = false, unsetPlaceholder = "not set"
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
  /** The person has not supplied this number. The field shows the placeholder instead of a
   *  figure, so the number on screen is not mistaken for one they typed, and the request
   *  leaves the field out so the model's own default applies and says so in the response. */
  unset?: boolean;
  /** What the empty field says. Defaults to "not set". */
  unsetPlaceholder?: string;
}) {
  const [localVal, setLocalVal] = useState(unset ? "" : formatInputNumber(val));
  const id = label.toLowerCase().replace(/[^a-z0-9]+/g, '-');

  useEffect(() => {
    setLocalVal(unset ? "" : formatInputNumber(val));
  }, [val, unset]);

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
        <input
          id={id}
          type="number"
          step={step}
          value={localVal}
          min={min}
          placeholder={unset ? unsetPlaceholder : undefined}
          aria-invalid={hasError ? "true" : undefined}
          title={
            unset
              ? `${label}: not supplied, so the model uses its own default. Type a figure to use yours.`
              : `${label}: ${val} ${unit} (↑/↓: ${step}, Shift+↑/↓: ${step * 10}, Ctrl+↑/↓: ${step * 100})`
          }
          onChange={(e) => {
            setLocalVal(e.target.value);
            onPreview?.(parseFloat(e.target.value));
          }}
          onBlur={() => flush()}
          onKeyDown={handleKeyDown}
          className={`bg-[#0d0d0d] border text-xs rounded-lg px-2 py-1.5 text-white w-28 text-right pr-9 placeholder:text-zinc-500 placeholder:text-left focus:outline-none transition-all ${
            hasError ? "border-red-500/50 focus:border-red-500 focus:ring-1 focus:ring-red-500/50 text-red-100" : "border-[#252525] focus:border-signal/60 focus:ring-1 focus:ring-signal/50"
          }`}
        />
        <span aria-hidden="true" className={`absolute right-2 top-1/2 -translate-y-1/2 text-xs pointer-events-none ${hasError ? "text-red-400" : "text-zinc-400"}`}>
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
