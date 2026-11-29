/**
 * SL-17 / SL-25: middle truncation for identifiers shown in tight chrome.
 *
 * End truncation hides the distinguishing part of a name ("Porsche 911 GT3 R
 * — Rear ARB Stiff Test 3" and "... Test 4" both become the same string), so
 * the global status bar keeps both ends and drops the middle instead.
 */
export function middleTruncate(text: string, max = 32): string {
  const value = (text ?? "").trim();
  if (max <= 0 || value.length <= max) return value;
  if (max <= 3) return value.slice(0, max);
  const keep = max - 1; // one character for the ellipsis
  const head = Math.ceil(keep / 2);
  const tail = keep - head;
  return `${value.slice(0, head)}…${tail > 0 ? value.slice(value.length - tail) : ""}`;
}

/** Full identifier for the native tooltip / screen readers. */
export function describeIdentifier(label: string, value: string): string {
  return `${label}: ${value}`;
}
