/**
 * One seat is a valid Team Pass.
 *
 * The user cancelled the three-seat minimum on 7 December. The pricing page, the FAQ,
 * the plan gate, the home page cadence and the settings blurb were all changed that
 * night, and one string survived the sweep: the Team Pass workspace gate was titled
 * "Team Pass Workspace (3+ seats)". A paying team admin sees that title, and it
 * contradicted a pricing page that no longer states a minimum and a checkout that
 * sells one seat.
 *
 * These tests hold both halves: the label that is rendered, and the absence of any
 * other sentence in the plan copy that puts a floor on seats.
 */
import { describe, it, expect } from "vitest";
import { readFileSync, readdirSync, statSync } from "node:fs";
import path from "node:path";

const FRONTEND_ROOT = new URL("..", import.meta.url).pathname;
const readFrontend = (rel: string) => readFileSync(path.join(FRONTEND_ROOT, rel), "utf8");

/** Every .ts/.tsx file under the directories that can render customer-facing copy. */
function sourceFiles(dirs: string[]): string[] {
  const out: string[] = [];
  const walk = (dir: string) => {
    for (const name of readdirSync(dir)) {
      const full = path.join(dir, name);
      if (statSync(full).isDirectory()) {
        if (name === "node_modules" || name === ".next") continue;
        walk(full);
      } else if (/\.tsx?$/.test(name)) {
        out.push(full);
      }
    }
  };
  for (const dir of dirs) walk(path.join(FRONTEND_ROOT, dir));
  return out;
}

/** A sentence that puts a floor on how many seats a Team Pass buys. */
const SEAT_MINIMUM = /(\d+\+?\s*seats?\s*(minimum|min)\b|minimum\s+(of\s+)?\d+\s*seats?\b|at least\s+\d+\s*seats?\b|\d+\+\s*seats?\b)/i;

describe("the Team Pass workspace gate", () => {
  it("is titled without a seat minimum", () => {
    const source = readFrontend("components/TeamSettings.tsx");
    const label = /<PlanGate[^>]*feature="([^"]+)"/.exec(source)?.[1];

    expect(label).toBe("Team Pass Workspace");
    expect(label).not.toMatch(/\d/);
  });
});

describe("no plan copy anywhere states a seat minimum", () => {
  it("finds none in the app, components, lib or contexts", () => {
    const offenders = sourceFiles(["app", "components", "lib", "contexts"])
      .filter((file) => SEAT_MINIMUM.test(readFileSync(file, "utf8")))
      .map((file) => path.relative(FRONTEND_ROOT, file));

    expect(offenders).toEqual([]);
  });

  it("still says what a Team Pass costs per seat, because that part is true", () => {
    const pricing = readFrontend("app/pricing/page.tsx");

    expect(pricing).toContain("$499");
    expect(pricing).toContain("per seat / year");
  });
});
