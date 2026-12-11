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
  className = "",
  title,
}: {
  label: string;
  value: string;
  max?: number;
  /** Character budget from `sm` up, where the row has room. Omit to truncate at `max` everywhere. */
  maxWide?: number;
  className?: string;
  title?: string;
}) {
  const full = describeIdentifier(label, value);
  const render = (limit: number, visibility: string) => (
    <span
      className={`inline-block align-baseline ${className} ${visibility}`}
      title={title ?? full}
      aria-label={full}
    >
      {middleTruncate(value, limit)}
    </span>
  );

  // Two renders of the same identifier rather than one budget for every width: a fixed budget
  // truncates a value the row has room for, which is the "cannot finish a name on a desktop" reading.
  // The hidden one is `display:none`, so it is out of the accessibility tree and only one label is read.
  if (maxWide === undefined || maxWide <= max) return render(max, "");
  return (
    <>
      {render(max, "sm:hidden")}
      {render(maxWide, "hidden sm:inline")}
    </>
  );
}
