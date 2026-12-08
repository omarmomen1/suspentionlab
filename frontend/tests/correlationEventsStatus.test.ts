import { describe, expect, it } from "vitest";
import { describeDetectionFailure, eventCountLabel, eventDetectionNote } from "../lib/eventDetectionStatus";

/**
 * A refused detector request must never read as "your data has no events".
 *
 * The body below is the one the live site returned on 2026-12-08 when the
 * audit account's trial had spent its run budget; the page used to catch it and
 * render "Events detected 0".
 */
const LIVE_403_BODY =
  '{"type":"https://api.suspensionlab.com/errors/http_403","title":"Application Error","status":403,' +
  '"detail":{"error":"TRIAL_LIMIT_EXCEEDED","limit_type":"SIMULATION_LIMIT",' +
  '"message":"Trial simulation limit reached (50/50 runs used).",' +
  '"what_limit_was_reached":"Simulation / Experiment Executions (50 runs limit)"}}';

describe("event detection status", () => {
  it("reports the API's own reason when the detector refuses the request", () => {
    const err = new Error(`API 403 Forbidden: ${LIVE_403_BODY}`);
    const result = { state: "unavailable" as const, reason: describeDetectionFailure(err) };

    expect(result.reason).toBe("Trial simulation limit reached (50/50 runs used).");
    expect(eventCountLabel(result)).toBe("Not available");
    expect(eventDetectionNote(result)).toBe("Trial simulation limit reached (50/50 runs used).");
  });

  it("names the status when the body carries no message", () => {
    expect(describeDetectionFailure(new Error("API 500 Internal Server Error: oops"))).toBe(
      "the detector request failed (500)",
    );
    expect(describeDetectionFailure(new Error("network down"))).toBe("the detector request failed");
    expect(describeDetectionFailure(undefined)).toBe("the detector request failed");
  });

  it("keeps a real zero as a zero, because that one was measured", () => {
    const zero = { state: "counted" as const, count: 0 };
    expect(eventCountLabel(zero)).toBe("0");
    expect(eventDetectionNote(zero)).toBeNull();
  });

  it("shows the count when the detector ran", () => {
    const six = { state: "counted" as const, count: 6 };
    expect(eventCountLabel(six)).toBe("6");
    expect(eventDetectionNote(six)).toBeNull();
  });

  it("has no answer before the detector has answered", () => {
    expect(eventCountLabel(null)).toBe("Not available");
    expect(eventDetectionNote(null)).toBeNull();
  });
});
