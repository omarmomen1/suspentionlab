"use client";

import React from "react";
import { middleTruncate, describeIdentifier } from "../lib/text";

/**
 * SL-17 / SL-25: a truncated identifier that never loses its full value.
 * The visible text is middle-truncated, the native `title` carries the whole
 * name, and `aria-label` gives screen readers the full identifier instead of
 * the clipped string.
 */
export default function TruncatedLabel({
  label,
  value,
  max = 32,
  maxWide,
  full = false,
  className = "",
  title,
}: {
  label: string;
  value: string;
  max?: number;
  /** Character budget from `sm` up, where the row has room. Omit to truncate at `max` everywhere. */
  maxWide?: number;
  /**
   * Below `sm`, show the whole value instead of truncating it. For a row that wraps rather than
   * scrolling, a middle ellipsis cuts a string the reader can already see in full.
   */
  full?: boolean;
  className?: string;
  title?: string;
}) {
  const fullText = describeIdentifier(label, value);
  const render = (text: string) => (
    <span
      // `min-w-0 break-words`: as a flex item this span will not shrink below its content width
      // without it, so a long value pushed the whole row wider than the phone and the page scrolled
      // sideways. With it the value wraps inside the room the row actually has.
      className={`inline-block min-w-0 break-words align-baseline ${className}`}
      title={title ?? fullText}
      aria-label={fullText}
    >
      {text}
    </span>
  );
  const phoneText = full ? value : middleTruncate(value, max);

  // Two renders of the same identifier rather than one budget for every width: a fixed budget
  // truncates a value the row has room for, which is the "cannot finish a name on a desktop" reading.
  // The visibility lives on a wrapper, not on the label itself: the label needs `inline-block`, and a
  // `hidden` on the same element loses to it in the display layer, which rendered both copies.
  if (maxWide === undefined || maxWide <= max) return render(phoneText);
  return (
    <>
      <span className="min-w-0 sm:hidden">{render(phoneText)}</span>
      <span className="hidden min-w-0 sm:inline">{render(middleTruncate(value, maxWide))}</span>
    </>
  );
}
