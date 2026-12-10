import { describe, expect, it } from "vitest";
import { parseEngineeringError } from "../components/sim/EngineeringErrorDisplay";

/**
 * A refused run must say which refusal it was.
 *
 * The card used to classify on words in the message and then replace the server's sentence with
 * one fixed cause: "Concurrent simulation limit for your workspace plan tier has been reached."
 * A workspace whose month was spent read that, and so did an account whose only other run was
 * still finishing - two different refusals, one story, and neither of them the server's. The
 * status decides now, and the server's sentence reaches the visitor when it sent one.
 */

const QUOTA_402 = {
  type: "https://api.suspensionlab.com/errors/http_402",
  title: "Application Error",
  status: 402,
  detail: "Monthly simulation quota reached (500/500 on the PRO plan for 2026-12). Upgrade your plan or buy simulation credits to continue.",
  request_id: "0d6f3f0f-6a1f-4a49-9f2f-2c9f0a6b1d21",
};

const LEASE_429 = {
  type: "https://api.suspensionlab.com/errors/http_429",
  title: "Application Error",
  status: 429,
  detail:
    "Concurrency limit reached: A run from an earlier request is still finishing, so this one was not started. Wait for it to finish and run this again. Your plan allows 1 run at a time, and upgrading raises that.",
  request_id: "5a1c9d02-3b7e-4c55-9f1a-8e2b0d4c6a13",
};

const asError = (body: Record<string, unknown>) => ({
  status: body.status as number,
  message: JSON.stringify(body),
});

describe("a 402, the month's allowance spent", () => {
  const parsed = parseEngineeringError(asError(QUOTA_402));

  it("reads as the sentence the server sent", () => {
    expect(parsed.cause).toBe(QUOTA_402.detail);
    expect(parsed.cause).not.toContain("workspace plan tier");
  });

  it("is named as the allowance, not as a concurrency problem", () => {
    expect(parsed.code).toBe("QUOTA_EXCEEDED");
    expect(parsed.where).toContain("Plan allowance");
    expect(parsed.nextAction).toContain("allowance");
  });

  it("keeps the original body for the next investigation", () => {
    expect(parsed.rawDetails).toContain("500/500 on the PRO plan");
  });
});

describe("a 429, the concurrency cap", () => {
  const parsed = parseEngineeringError(asError(LEASE_429));

  it("reads as the sentence the server sent, not as a quota story", () => {
    expect(parsed.cause).toBe(LEASE_429.detail);
    expect(parsed.cause).not.toContain("workspace plan tier");
    expect(parsed.code).not.toBe("QUOTA_EXCEEDED");
    expect(parsed.code).toBe("CONCURRENCY_CAP");
  });

  it("tells the visitor to wait for the run that is holding the slot", () => {
    expect(parsed.nextAction).toContain("Wait");
    expect(parsed.impact).toContain("not started");
  });
});

describe("a refusal with no usable detail", () => {
  it("says which refusal it was, from the status, without inventing a sentence", () => {
    const parsed = parseEngineeringError({ status: 402, message: '{"status":402}' });
    expect(parsed.cause).toBe("This workspace has used its monthly simulation allowance.");
    expect(parsed.cause).not.toContain("[object Object]");
    expect(parsed.rawDetails).toBeDefined();
  });

  it("falls back for a 429 too, and still does not claim a quota", () => {
    const parsed = parseEngineeringError({ status: 429, message: '{"status":429}' });
    expect(parsed.cause).toBe(
      "This account's concurrency limit is already in use by a run that has not finished.",
    );
    expect(parsed.code).toBe("CONCURRENCY_CAP");
  });
});

describe("the status decides, not the words", () => {
  it("treats a 429 whose text mentions quota as the concurrency cap", () => {
    const parsed = parseEngineeringError({
      status: 429,
      message: JSON.stringify({ status: 429, detail: "Rate limit reached on the quota of concurrent runs." }),
    });
    expect(parsed.code).toBe("CONCURRENCY_CAP");
    expect(parsed.cause).toBe("Rate limit reached on the quota of concurrent runs.");
  });

  it("still recognises an allowance refusal that carries no status at all", () => {
    const parsed = parseEngineeringError("HTTP 429: Worker rate limit exceeded. Concurrency quota full.");
    expect(parsed.code).toBe("QUOTA_EXCEEDED");
    expect(parsed.cause).toContain("limit");
  });
});
