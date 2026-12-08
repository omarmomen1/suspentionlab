/**
 * What the correlation cockpit is allowed to say about event detection.
 *
 * The detector runs on the server and can refuse the request: a trial that has
 * spent its run budget, a plan at its monthly quota, a concurrency cap, or a
 * plain 500. The page used to catch every one of those and render an empty
 * list, so a refusal appeared as "Events detected 0" - a number that reads as
 * "your data has no events in it" when nothing was ever analysed.
 *
 * A refused request is not a result. This module turns the refusal into the
 * words the page shows instead of a count.
 */

export type EventDetectionResult =
  | { state: "counted"; count: number }
  | { state: "unavailable"; reason: string };

const MAX_REASON_LENGTH = 140;

/** Pull the API's own explanation out of a thrown error, or say what failed. */
export function describeDetectionFailure(err: unknown): string {
  const raw =
    err instanceof Error ? err.message : typeof err === "string" ? err : "";

  const message = /"message"\s*:\s*"([^"]+)"/.exec(raw);
  if (message && message[1].trim()) {
    const reason = message[1].trim();
    return reason.length > MAX_REASON_LENGTH
      ? `${reason.slice(0, MAX_REASON_LENGTH - 1)}…`
      : reason;
  }

  const status = /\bAPI (\d{3})\b/.exec(raw);
  if (status) {
    return `the detector request failed (${status[1]})`;
  }

  return "the detector request failed";
}

/** The number the panel shows: a count only when the detector actually ran. */
export function eventCountLabel(result: EventDetectionResult | null): string {
  if (!result) return "Not available";
  return result.state === "counted" ? `${result.count}` : "Not available";
}

/** The one-line reason shown beside "Not available", or null when there is none. */
export function eventDetectionNote(result: EventDetectionResult | null): string | null {
  if (!result || result.state === "counted") return null;
  return result.reason;
}
