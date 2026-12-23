import { describe, it, expect } from "vitest";
import { humanError, planRefusal } from "../lib/planRefusal";

const ENTERPRISE_403 =
  'Timeline events: API 403 : {"type":"https://api.suspensionlab.com/errors/http_403","title":"Application Error","status":403,"detail":"This feature requires the ENTERPRISE plan. Upgrade at /pricing to unlock it.","instance":"/api/v1/timeline","request_id":"a81727ef-860b-48a4-b2ac-85363b19684c"}';

describe("planRefusal", () => {
  it("reads a named plan refusal out of the RFC 7807 body", () => {
    expect(planRefusal(ENTERPRISE_403, "ENTERPRISE")).toEqual({ plan: "ENTERPRISE", reason: "plan" });
  });

  it("reads a Pro refusal when the body names Pro", () => {
    const raw = 'This feature requires the PRO plan. Upgrade at /pricing to unlock it.';
    expect(planRefusal(raw, "ENTERPRISE")).toEqual({ plan: "PRO", reason: "plan" });
  });

  it("treats an expired evaluation as a plan state, not a failure", () => {
    const raw =
      'Timeline events: API 403 : {"detail":"Your 7-day evaluation period has expired. Simulations and mutations are disabled.","limit_type":"TRIAL_EXPIRED"}';
    expect(planRefusal(raw, "ENTERPRISE")).toEqual({ plan: "ENTERPRISE", reason: "trial_expired" });
  });

  it("keeps the plan named by a trial body that also names one", () => {
    const raw = '{"limit_type":"TRIAL_EXPIRED","detail":"Your trial has expired. This feature requires the PRO plan."}';
    expect(planRefusal(raw, "ENTERPRISE")).toEqual({ plan: "PRO", reason: "trial_expired" });
  });

  it("returns null for failures that are not about a plan", () => {
    expect(planRefusal("Timeline events: request failed", "ENTERPRISE")).toBeNull();
    expect(planRefusal('{"status":500,"detail":"Internal error"}', "ENTERPRISE")).toBeNull();
  });
});

describe("humanError", () => {
  it("keeps the detail sentence and drops the payload", () => {
    const out = humanError(ENTERPRISE_403);
    expect(out).toBe("Timeline events: This feature requires the ENTERPRISE plan.");
    expect(out).not.toContain("request_id");
    expect(out).not.toContain("{");
  });

  it("joins several failures without printing any JSON", () => {
    const out = humanError(`${ENTERPRISE_403} | Decisions: API 403 : {"detail":"This feature requires the ENTERPRISE plan."}`);
    expect(out).toContain("Timeline events:");
    expect(out).toContain("Decisions:");
    expect(out).not.toContain('"');
  });

  it("falls back to the message head when there is no detail", () => {
    expect(humanError("Decisions: request failed")).toBe("Decisions: request failed");
  });
});
