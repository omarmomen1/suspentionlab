/**
 * /api/v1/kinematics/info was read as `.then((res) => (res.ok ? res.json() : null))`, so any non-200
 * became null with no message, and the solver chip went on printing its defaults - "python_reference"
 * and "3.0" - as though it had read them. A refusal that turns into nothing, and a default that reads
 * as a finding.
 *
 * The first repair gave the chip an error message but left the defaults in place, and both of them were
 * truthy, so the `backendInfoError ? "unknown" : ...` fallbacks behind them could never fire: the chips
 * still printed a backend and a version nobody had read. That is why the decision now lives in
 * `lib/solverProvenance.ts` and is tested as behaviour instead of as a string in the page.
 */
import { describe, expect, it } from "vitest";
import fs from "node:fs";
import path from "node:path";
import { solverChip, UNREAD_SOLVER } from "../lib/solverProvenance";

const page = fs.readFileSync(path.join(__dirname, "..", "app", "kinematics", "page.tsx"), "utf8");

const unread = { backend: "", solver_version: "", cpp_loaded: false, fallback: false };

describe("a refused solver-info call says so", () => {
  it("no longer converts a non-200 into null", () => {
    expect(page).not.toContain("res.ok ? res.json() : null");
  });

  it("reads the reason out of the response", () => {
    expect(page).toContain('fetchWithAuth("/api/v1/kinematics/info")');
    expect(page).toContain("if (!res.ok)");
    expect(page).toContain("setBackendInfoError");
  });

  it("does not seed its state with a backend or a version nobody read", () => {
    // The two placeholders that made the "unknown" branch unreachable.
    expect(page).not.toContain('backend: "python_reference",\n    cpp_loaded: false');
    expect(page).not.toContain('solver_version: "3.0",\n  });');
    expect(page).toContain("solverChip(result, backendInfo, backendInfoError, {");
  });
});

describe("what the chips may print", () => {
  it("prints nothing it did not read: an empty read says unknown, not python_reference", () => {
    expect(solverChip(null, unread, null)).toEqual({
      backend: UNREAD_SOLVER,
      version: UNREAD_SOLVER,
    });
  });

  it("says unknown when the read failed, even if state still holds something", () => {
    const stale = { backend: "python_reference", solver_version: "3.0", cpp_loaded: false, fallback: false };
    expect(solverChip(null, stale, "The solver's own info could not be read")).toEqual({
      backend: UNREAD_SOLVER,
      version: UNREAD_SOLVER,
    });
  });

  it("prints what the info call returned when it returned it", () => {
    const read = { backend: "C++ (kinematics_core)", solver_version: "kinematics-core-v3.0-authoritative-cpp20", cpp_loaded: true };
    expect(solverChip(null, read, null)).toEqual({
      backend: "C++ (kinematics_core)",
      version: "kinematics-core-v3.0-authoritative-cpp20",
    });
  });

  it("prefers the solve's own provenance over the info call's", () => {
    const read = { backend: "C++ (kinematics_core)", solver_version: "kinematics-core-v3.0-authoritative-cpp20", cpp_loaded: true };
    expect(
      solverChip({ active_backend: "python_reference", solver_version: "python-reference-v3.0" }, read, null),
    ).toEqual({ backend: "python_reference", version: "python-reference-v3.0" });
  });

  it("names the last identity it read when the refusal is a quota, not an outage", () => {
    // A 402 means the account is out of runs. The app knows which solver it is talking to
    // and is choosing not to spend a call, so "unknown" would be both unhelpful and false.
    const lastKnown = { backend: "C++ (kinematics_core)", solver_version: "kinematics-core-v3.0-cpp20", cpp_loaded: true };
    expect(
      solverChip(null, lastKnown, "Monthly simulation quota reached", {
        errorKind: "quota",
        lastKnown,
      }),
    ).toEqual({
      backend: "C++ (kinematics_core)",
      version: "kinematics-core-v3.0-cpp20",
      note: "last known - quota reached",
    });
  });

  it("still says unknown for a quota refusal with nothing read behind it", () => {
    expect(
      solverChip(null, unread, "Monthly simulation quota reached", { errorKind: "quota", lastKnown: unread }),
    ).toEqual({ backend: UNREAD_SOLVER, version: UNREAD_SOLVER });
  });

  it("does not dress an outage up as a known identity", () => {
    const lastKnown = { backend: "C++ (kinematics_core)", solver_version: "kinematics-core-v3.0-cpp20" };
    expect(
      solverChip(null, lastKnown, "The solver's own info could not be read", {
        errorKind: "unavailable",
        lastKnown,
      }),
    ).toEqual({ backend: UNREAD_SOLVER, version: UNREAD_SOLVER });
  });

  it("does not invent the half it is missing", () => {
    // A solve that carries a backend but no version, with no info read behind it.
    expect(solverChip({ active_backend: "cpp" }, unread, null)).toEqual({
      backend: "cpp",
      version: UNREAD_SOLVER,
    });
  });
});
