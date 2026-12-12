import { describe, expect, it } from "vitest";
import { isPublicPath, isSharedReportLink } from "../lib/publicRoutes";

/**
 * A shared report link must open for the person it was sent to.
 *
 * The API serves GET /reports/{token} with no auth at all - the token is the capability on both
 * sides - but /report was not a public route, so the middleware bounced every anonymous recipient
 * to the login page. These tests pin the narrow opening: the share path only, not the owner's
 * /report index and not anything deeper.
 */

describe("a shared report link", () => {
  it("is open to a visitor with no session", () => {
    expect(isPublicPath("/report/697761f6-5b6f-4c4d-81c9-314c7d13cdd5")).toBe(true);
    expect(isSharedReportLink("/report/697761f6-5b6f-4c4d-81c9-314c7d13cdd5")).toBe(true);
  });

  it("is still open when the link carries a trailing slash", () => {
    expect(isPublicPath("/report/abc123/")).toBe(true);
  });

  it("does not open the owner's own report index", () => {
    expect(isPublicPath("/report")).toBe(false);
    expect(isSharedReportLink("/report")).toBe(false);
  });

  it("does not open anything deeper under the report path", () => {
    expect(isPublicPath("/report/abc123/edit")).toBe(false);
    expect(isPublicPath("/report/abc123/print/2")).toBe(false);
  });

  it("does not open a studio or a page behind the guard", () => {
    for (const path of ["/quarter-car", "/evaluation", "/garage", "/optimize"]) {
      expect(isPublicPath(path)).toBe(false);
    }
  });

  it("keeps the pages that were already public public", () => {
    // /setup-reports was added to the guard's list on master while this branch moved the list into
    // lib/publicRoutes.ts; the move must not drop it.
    for (const path of ["/", "/pricing", "/setup-reports", "/docs", "/auth/login", "/auth/register", "/legal/terms", "/health", "/ready"]) {
      expect(isPublicPath(path)).toBe(true);
    }
  });
});
