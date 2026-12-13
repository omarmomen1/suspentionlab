/**
 * The page may not name a run the database does not have, and may not print a number nobody measured.
 *
 * On the 13 Dec build (ee8d4225) the landing page said both things at once, two cards apart: the
 * evidence graph reported `SimulationRun:RUN-E7A13738 does not exist in the authoritative database`
 * while the solver card claimed CONVERGED, "Residual < 1e-6 across window" and "Compute Time: 38 ms"
 * for that same id - and the artifact the card actually held was RUN-208D3621.
 *
 * The id was real once. A trial reset deletes the account's runs and re-seeds one under a new random
 * label (scripts/reset_trial.py -> TrialService.reset_trial_organization), and the browser kept the
 * old label in localStorage. Nothing reconciled the two. The three numbers were never real at all:
 * they were defaults and literals in the component.
 *
 * These tests pin the rule in three places: the resolver that decides which run a page holds, the
 * card that prints solver status, and the source of every landing surface.
 */
import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

import { heldRun, listedRuns, rememberedRunIsMissing, runCheckFailure } from "../lib/heldRun";
import SimulationStatus, { NOT_REPORTED } from "../components/engineering/SimulationStatus";

(globalThis as any).React = React;

const RUN_A = { label: "RUN-208D3621", title: "FS EV Baseline Corner Entry Simulation" };
const RUN_B = { label: "RUN-E7A13738", title: "FS EV Baseline Corner Entry Simulation" };

function text(html: string): string {
  return html
    .replace(/<[^>]*>/g, " ")
    .replace(/&#x27;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&amp;/g, "&")
    .replace(/\s+/g, " ");
}

function renderStatus(props: React.ComponentProps<typeof SimulationStatus>): string {
  return text(renderToStaticMarkup(React.createElement(SimulationStatus, props)));
}

/**
 * Blank out comments, keeping the line count so a reported line still points at the real line.
 * Same reason as tests/landingClaimsAreRead.test.ts: this file's own explanation of the defect
 * quotes the literals it forbids, and a line-by-line check would read the quote as code.
 */
function stripComments(source: string): string {
  let out = "";
  let inBlock = false;
  for (let i = 0; i < source.length; i++) {
    const pair = source.slice(i, i + 2);
    if (!inBlock && pair === "/*") {
      inBlock = true;
      out += "  ";
      i += 1;
      continue;
    }
    if (inBlock && pair === "*/") {
      inBlock = false;
      out += "  ";
      i += 1;
      continue;
    }
    if (!inBlock && pair === "//") {
      while (i < source.length && source[i] !== "\n") {
        out += " ";
        i += 1;
      }
      if (i < source.length) out += "\n";
      continue;
    }
    if (inBlock) {
      out += source[i] === "\n" ? "\n" : " ";
      continue;
    }
    out += source[i];
  }
  return out;
}

describe("which run a page is holding", () => {
  it("keeps the workspace's run when the registry lists it", () => {
    expect(heldRun(RUN_B.label, [RUN_A, RUN_B])).toEqual(RUN_B);
  });

  it("does not keep a remembered id the registry did not return", () => {
    const held = heldRun("RUN-E7A13738", [RUN_A]);
    expect(held).toEqual(RUN_A);
    expect(held?.label).not.toBe("RUN-E7A13738");
  });

  it("reports the remembered id as missing only once the registry has answered", () => {
    expect(rememberedRunIsMissing("RUN-E7A13738", [RUN_A])).toBe(true);
    expect(rememberedRunIsMissing("RUN-E7A13738", [RUN_A, RUN_B])).toBe(false);
    expect(rememberedRunIsMissing(null, [])).toBe(false);
  });

  it("holds nothing when the registry returned nothing", () => {
    expect(heldRun("RUN-E7A13738", [])).toBeNull();
    expect(heldRun(null, null)).toBeNull();
  });

  it("drops rows that cannot name a run", () => {
    const rows = [{ label: "" }, { label: "  " }, RUN_A, null] as any;
    expect(listedRuns(rows)).toEqual([RUN_A]);
  });

  it("ignores whitespace around a remembered id instead of treating it as another run", () => {
    expect(heldRun(" RUN-208D3621 ", [RUN_A])).toEqual(RUN_A);
  });
});

describe("only a 404 clears a remembered run", () => {
  it("clears when the registry says it does not have the run", () => {
    expect(runCheckFailure({ status: 404 })).toBe("missing");
  });

  it("does not clear when the registry could not be reached", () => {
    // A sleeping free instance, a 502 from the proxy, a dropped connection and a timeout are all
    // evidence about the network. Clearing on one of those deletes a real run's id.
    expect(runCheckFailure({ status: 502 })).toBe("unverified");
    expect(runCheckFailure({ status: 401 })).toBe("unverified");
    expect(runCheckFailure(new Error("Failed to fetch"))).toBe("unverified");
    expect(runCheckFailure(undefined)).toBe("unverified");
  });
});

describe("the solver card prints only what it was given", () => {
  it("does not print CONVERGED for an idle workspace", () => {
    const shown = renderStatus({ status: "IDLE", lastRunLabel: null });
    expect(shown).toContain("IDLE");
    expect(shown).not.toContain("CONVERGED");
  });

  it("prints the state it was handed, not a better-sounding one", () => {
    expect(renderStatus({ status: "COMPLETED" })).toContain("COMPLETED");
    expect(renderStatus({ status: "FAILED" })).toContain("FAILED");
    expect(renderStatus({ status: "RUNNING" })).toContain("RUNNING");
  });

  it("prints UNKNOWN when it was handed no state, or one the app does not emit", () => {
    expect(renderStatus({})).toContain("UNKNOWN");
    expect(renderStatus({ status: null })).toContain("UNKNOWN");
    expect(renderStatus({ status: "CONVERGED" })).not.toContain("CONVERGED");
    expect(renderStatus({ status: "CONVERGED" })).toContain("UNKNOWN");
  });

  it("says the run did not report convergence and compute time rather than defaulting them", () => {
    const shown = renderStatus({ status: "COMPLETED", lastRunLabel: "RUN-208D3621" });
    expect(shown).toContain("RUN-208D3621");
    // Both the convergence line and the compute-time line.
    expect(shown.split(NOT_REPORTED).length - 1).toBeGreaterThanOrEqual(2);
    expect(shown).not.toMatch(/38\s*ms/);
    expect(shown).not.toContain("Residual < 1e-6");
  });

  it("prints a compute time and a convergence line only when it was handed one", () => {
    const shown = renderStatus({
      status: "COMPLETED",
      convergence: "residual 3e-7 (reported)",
      executionTimeMs: 412,
      lastRunLabel: "RUN-208D3621",
    });
    expect(shown).toContain("412 ms");
    expect(shown).toContain("residual 3e-7 (reported)");
  });

  it("says there is no run when it was handed none", () => {
    expect(renderStatus({ status: "IDLE", lastRunLabel: null })).toContain("no run");
  });
});

/**
 * The literals that got here. A component that renders a measurement may not carry a number or a
 * tolerance of its own: it reads them from the run, or it says the run did not report them. This is
 * the cheap version of a lint rule, and it covers the landing page and the components it mounts.
 */
const LANDING_SURFACES = [
  "app/page.tsx",
  "components/CommandCenterWorkspace.tsx",
  "components/WorkspaceStatusBar.tsx",
  "components/engineering/SimulationStatus.tsx",
];

const SURFACE_DIRS = ["components/engineering", "components/v2"];

const TYPED_MEASUREMENTS: { name: string; pattern: RegExp }[] = [
  {
    name: "a solve time typed in",
    pattern: /(?<![\w.])38(?![\w.])/,
  },
  {
    name: "a convergence tolerance typed in",
    pattern: /Residual\s*<\s*1e-6/,
  },
];

/** Known literals that are not measurements. Every entry names what removes it. */
const KNOWN: { file: string; match: string; reason: string }[] = [
  {
    file: "components/v2/LandingHero3D.tsx",
    match: "38",
    reason: "camera field of view for the hero schematic, not a measurement; nothing to remove",
  },
];

function surfaceFiles(): string[] {
  const files = [...LANDING_SURFACES];
  for (const dir of SURFACE_DIRS) {
    for (const entry of readdirSync(path.resolve(process.cwd(), dir))) {
      if (entry.endsWith(".tsx") || entry.endsWith(".ts")) files.push(`${dir}/${entry}`);
    }
  }
  return Array.from(new Set(files));
}

describe("no landing surface types a measurement", () => {
  for (const rule of TYPED_MEASUREMENTS) {
    it(`nothing carries ${rule.name}`, () => {
      const offenders: string[] = [];
      for (const file of surfaceFiles()) {
        let source: string;
        try {
          source = readFileSync(path.resolve(process.cwd(), file), "utf8");
        } catch {
          continue;
        }
        const code = stripComments(source);
        code.split("\n").forEach((line, i) => {
          if (!rule.pattern.test(line)) return;
          const excused = KNOWN.some(
            (k) => k.file === file && line.includes(k.match) && rule.pattern.test(k.match)
          );
          if (!excused) offenders.push(`${file}:${i + 1}: ${line.trim()}`);
        });
      }
      expect(offenders).toEqual([]);
    });
  }
});

describe("the landing page names the run it holds, never the one it remembered", () => {
  const commandCenter = readFileSync(
    path.resolve(process.cwd(), "components/CommandCenterWorkspace.tsx"),
    "utf8"
  );
  const statusBar = readFileSync(path.resolve(process.cwd(), "components/WorkspaceStatusBar.tsx"), "utf8");

  it("the evidence graph roots on the held run", () => {
    expect(commandCenter).toMatch(/runLabel=\{held\.label\}/);
    expect(commandCenter).not.toMatch(/runLabel=\{simulation\.activeRunId/);
  });

  it("the command center reads the confirmed run, not the remembered one", () => {
    expect(commandCenter).not.toMatch(/simulation\.activeRunId/);
    expect(commandCenter).toContain("confirmedRunId");
  });

  it("the global status bar does not print the remembered run", () => {
    expect(statusBar).not.toMatch(/Active Run: \{simulation\.activeRunId/);
    expect(statusBar).toContain("confirmedRunId");
  });
});
