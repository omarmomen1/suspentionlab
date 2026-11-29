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
  className = "",
  title,
}: {
  label: string;
  value: string;
  max?: number;
  className?: string;
  title?: string;
}) {
  const full = describeIdentifier(label, value);
  return (
    <span
      className={`inline-block align-baseline ${className}`}
      title={title ?? full}
      aria-label={full}
    >
      {middleTruncate(value, max)}
    </span>
  );
}
