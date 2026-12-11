/**
 * /api/v1/kinematics/info was read as `.then((res) => (res.ok ? res.json() : null))`, so any non-200
 * became null with no message, and the solver chip went on printing its defaults - "python_reference"
 * and "3.0" - as though it had read them. A refusal that turns into nothing, and a default that reads
 * as a finding.
 *
 * This is a wiring assertion: the page reaches this state only through a request in an effect, and
 * the harness renders statically. What it pins is that the call reads its response the way the two
 * solve calls in the same file do, and that the chip has somewhere to say it could not read.
 */
import { describe, expect, it } from "vitest";
import fs from "node:fs";
import path from "node:path";

const page = fs.readFileSync(path.join(__dirname, "..", "app", "kinematics", "page.tsx"), "utf8");

describe("a refused solver-info call says so", () => {
  it("no longer converts a non-200 into null", () => {
    expect(page).not.toContain("res.ok ? res.json() : null");
  });

  it("reads the reason out of the response", () => {
    expect(page).toContain('fetchWithAuth("/api/v1/kinematics/info")');
    expect(page).toContain("if (!res.ok)");
    expect(page).toContain("setBackendInfoError");
  });

  it("does not print a backend or version nobody read", () => {
    expect(page).toContain('(backendInfoError ? "unknown" : "python_reference")');
    expect(page).toContain('(backendInfoError ? "unknown" : "3.0")');
    expect(page).toContain('data-testid="solver-info-unread"');
  });
});
