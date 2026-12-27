/**
 * The ledger has to cover the app, not the other way round.
 *
 * Three failures this catches, in the order they would hurt:
 *   1. a number appears in the app with no ledger row, so a reader cannot tell whether it is
 *      measured, derived from their inputs, or a model output resting on an assumption;
 *   2. a ledger row names a number the app no longer shows, so the audit document describes a
 *      product that is not there;
 *   3. a row says SIMULATION and does not say what measurement would end the simulation, which
 *      turns an honest label into a shrug.
 */

import { readFileSync, readdirSync, statSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

import { NUMBER_LEDGER, PREFIX_PAGE, ledgerEntry, pageEvidence, pagesWithNumbers } from "../lib/numberLedger";

const ROOT = process.cwd();
const NUMBER_ID = /"([a-z0-9-]+\.number\.[a-z0-9_]+)"/g;

function sourceFiles(dir: string): string[] {
  const out: string[] = [];
  for (const entry of readdirSync(dir)) {
    const full = path.join(dir, entry);
    const stat = statSync(full);
    if (stat.isDirectory()) {
      if (entry === "node_modules" || entry === ".next") continue;
      out.push(...sourceFiles(full));
    } else if (entry.endsWith(".ts") || entry.endsWith(".tsx")) {
      out.push(full);
    }
  }
  return out;
}

/** Every number id the app declares, and the files that declare it. */
function declaredNumbers(): Map<string, string[]> {
  const found = new Map<string, string[]>();
  const files = [...sourceFiles(path.join(ROOT, "app")), ...sourceFiles(path.join(ROOT, "components"))];
  for (const file of files) {
    const text = readFileSync(file, "utf8");
    for (const match of text.matchAll(NUMBER_ID)) {
      const id = match[1];
      const rel = path.relative(ROOT, file);
      found.set(id, [...(found.get(id) ?? []), rel]);
    }
  }
  return found;
}

describe("the number ledger covers the app", () => {
  const declared = declaredNumbers();

  it("finds the numbers the app declares", () => {
    // A guard on the guard: if the extraction stops matching, the coverage test below would
    // pass on an empty set and stop protecting anything.
    expect(declared.size).toBeGreaterThan(100);
  });

  it("has a row for every number the app displays", () => {
    const missing = [...declared.keys()].filter((id) => !NUMBER_LEDGER[id]).sort();
    expect(missing, `numbers shown with no ledger row: ${missing.join(", ")}`).toEqual([]);
  });

  it("has no row for a number the app no longer displays", () => {
    const stale = Object.keys(NUMBER_LEDGER)
      .filter((id) => !declared.has(id))
      .sort();
    expect(stale, `ledger rows with no number in the app: ${stale.join(", ")}`).toEqual([]);
  });

  it("names the measurement that would close every simulation", () => {
    const shrugs = Object.entries(NUMBER_LEDGER)
      .filter(([, entry]) => entry.cls === "SIMULATION" && !(entry.closesWith ?? "").trim())
      .map(([id]) => id);
    expect(shrugs).toEqual([]);
  });

  it("points every row at a route that exists", () => {
    const missing = Object.entries(PREFIX_PAGE)
      .filter(([, route]) => {
        try {
          return !statSync(path.join(ROOT, "app", route.replace(/^\//, ""))).isDirectory();
        } catch {
          return true;
        }
      })
      .map(([prefix, route]) => `${prefix} -> ${route}`);
    expect(missing).toEqual([]);
  });

  it("classifies each number exactly once", () => {
    const classes = new Set(["MEASURED", "DERIVED", "PUBLISHED", "SIMULATION", "COUNT"]);
    const bad = Object.entries(NUMBER_LEDGER)
      .filter(([, entry]) => !classes.has(entry.cls))
      .map(([id]) => id);
    expect(bad).toEqual([]);
  });

  it("counts a page's simulations from the same rows the cockpit badges use", () => {
    const apexsim = pageEvidence("/apexsim");
    expect(apexsim).not.toBeNull();
    expect(apexsim!.total).toBe(7);
    expect(apexsim!.simulation.map((s) => s.id)).toEqual([
      "apexsim.number.lap_time",
      "apexsim.number.peak_lat_g",
      "apexsim.number.min_plank_clearance",
      "apexsim.number.min_bumpstop_margin",
      "apexsim.number.understeer_gradient",
      "apexsim.number.lltd_aero_balance",
    ]);
    // The conservation check is arithmetic inside the run, not a simulation.
    expect(ledgerEntry("apexsim.number.conservation_check")!.cls).toBe("DERIVED");
  });

  it("leaves a page whose numbers are measured out of the simulation notice", () => {
    const telemetry = pageEvidence("/telemetry")!;
    expect(telemetry.simulation).toEqual([]);
    const correlation = pageEvidence("/correlation")!;
    expect(correlation.simulation).toEqual([]);
  });

  it("lists a route once per page, with its numbers", () => {
    const pages = pagesWithNumbers();
    expect(new Set(pages).size).toBe(pages.length);
    expect(pages).toContain("/lap-sim");
    expect(pages).toContain("/handling");
  });
});
