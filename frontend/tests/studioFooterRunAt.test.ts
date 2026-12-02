import { describe, expect, it } from "vitest";
import { formatRunAt } from "../components/studio/StudioFooter";

describe("formatRunAt", () => {
  it("drops the microseconds and the offset", () => {
    const out = formatRunAt("2026-12-02T12:08:17.251915+00:00");
    expect(out).toMatch(/Dec 2, 2026/);
    expect(out).not.toMatch(/251915|\+00:00|T12/);
  });
  it("leaves a value that is not a date alone", () => {
    expect(formatRunAt("not a date")).toBe("not a date");
  });
});
