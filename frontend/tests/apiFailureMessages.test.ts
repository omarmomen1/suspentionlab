import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { formatApiError } from "../lib/api_client";

/**
 * A refusal must reach the visitor as the sentence the server sent.
 *
 * On production a trial account at its vehicle limit pressed Save and the toast read
 * "[object Object]": the API had answered with application/problem+json whose detail is an object,
 * and five call sites stringified that detail themselves instead of letting the shared formatter
 * read it. The body below is the exact one the API returned for that refusal.
 */

const VEHICLE_LIMIT_403 = {
  type: "https://api.suspensionlab.com/errors/http_403",
  title: "Application Error",
  status: 403,
  detail: {
    error: "TRIAL_LIMIT_EXCEEDED",
    limit_type: "VEHICLE_LIMIT",
    message: "Trial vehicle limit reached (1/1 vehicle used).",
    what_limit_was_reached: "Vehicle / Project Limit (1 vehicle limit)",
    current_usage: {
      status: "ACTIVE",
      is_expired: false,
      day_label: "Day 1 of 7",
      simulation_run_limit: 50,
      simulation_run_count: 0,
      vehicle_project_limit: 1,
      vehicle_project_count: 1,
      vehicles_remaining: 0,
    },
    what_remains_available: ["Every studio, every seeded setup, and the runs you have left"],
    how_to_request_continuation: "Reply to your evaluation email to ask for another vehicle.",
  },
  instance: "/api/v1/profiles/",
  request_id: "0d6f3f0f-6a1f-4a49-9f2f-2c9f0a6b1d21",
};

describe("a refused save", () => {
  it("reads as the sentence the server sent, not as a JavaScript object", () => {
    const msg = formatApiError(VEHICLE_LIMIT_403, "Could not save this setup");
    expect(msg).toBe("Could not save this setup: Trial vehicle limit reached (1/1 vehicle used).");
    expect(msg).not.toContain("[object Object]");
  });

  it("keeps a plain string detail as it is", () => {
    const msg = formatApiError({ detail: "A setup with that name already exists." }, "Could not save this setup");
    expect(msg).toBe("Could not save this setup: A setup with that name already exists.");
  });

  it("still says something usable when the body carries no message at all", () => {
    const msg = formatApiError({}, "Could not save this setup");
    expect(msg).toBe("Could not save this setup: Unknown error (server returned no message)");
    expect(msg).not.toContain("[object Object]");
  });
});

describe("the call sites that used to stringify the detail themselves", () => {
  const FILES = [
    "app/quarter-car/page.tsx",
    "app/full-car/page.tsx",
    "app/half-car/page.tsx",
    "app/handling/page.tsx",
    "app/garage/page.tsx",
    "lib/reportExport.ts",
  ];

  // The shape of the mistake, not its spelling. Someone being careful writes `String(errBody?.detail)`;
  // someone in a hurry writes `String(errBody.detail)`. Both are the same defect, and so is a template
  // literal that interpolates the detail straight into the toast. Pinning the exact old strings would
  // only have guarded against the typo.
  const STRINGIFIED = /String\(\s*[^()]*?(?:\?\.|\.)\s*detail\b/;
  const INTERPOLATED = /\$\{[^}]*?(?:\?\.|\.)\s*detail\b/;

  function offenders(source: string): string[] {
    return source
      .split("\n")
      .map((text, i) => ({ n: i + 1, text: text.trim() }))
      .filter(({ text }) => STRINGIFIED.test(text) || INTERPOLATED.test(text))
      .map(({ n, text }) => `${n}: ${text}`);
  }

  it("catches the shape, whichever way it is spelled", () => {
    expect(offenders('const msg = String(errBody.detail);')).toHaveLength(1);
    expect(offenders('const msg = String(errBody?.detail);')).toHaveLength(1);
    expect(offenders('const msg = String(errBody.detail ?? "");')).toHaveLength(1);
    expect(offenders("const msg = `Could not save: ${errBody?.detail}`;")).toHaveLength(1);
    expect(offenders('const msg = formatApiError(errBody, "Could not save this setup");')).toHaveLength(0);
    expect(offenders("const msg = formatApiError(errBody, `Failed to save (${r.status})`);")).toHaveLength(0);
  });

  it.each(FILES)("%s lets the shared formatter own the sentence", (file) => {
    const source = readFileSync(join(__dirname, "..", file), "utf8");
    expect(offenders(source)).toEqual([]);
    expect(source).toContain("formatApiError");
  });
});
