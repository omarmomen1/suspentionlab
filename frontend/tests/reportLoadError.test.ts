import { describe, it, expect } from "vitest";
import { classifyReportLoadError } from "../lib/reportLoadError";

describe("classifyReportLoadError", () => {
  it("maps the production 401 text to signed_out", () => {
    expect(classifyReportLoadError('API 401 : {"status":401,"detail":"Invalid or expired token."}')).toBe("signed_out");
  });
  it("maps 403 to plan", () => {
    expect(classifyReportLoadError("API 403 Forbidden: {}")).toBe("plan");
  });
  it("leaves other failures alone", () => {
    expect(classifyReportLoadError("API 500 : boom")).toBe("other");
    expect(classifyReportLoadError(null)).toBe("other");
  });
});
