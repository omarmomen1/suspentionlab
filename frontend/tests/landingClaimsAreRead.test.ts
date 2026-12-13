import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

/**
 * A claim on the landing page or the dashboard must be read from something, not typed in.
 *
 * Six defects of one shape reached production this week: a card badged MEASURED over six tiles that
 * each read UNVALIDATED, a telemetry card titled with a session nothing had opened, a six-stage chain
 * whose every stage hardcoded its tier, a hardcoded PRO badge on the wordmark, "In progress" over a
 * NOT_RUN status, and a fabricated run id. Each was a reasonable local decision in a codebase that
 * already had the right answer available - `activeVehicleContext` neutralises the built-in defaults,
 * `gateValidatedTier` downgrades a VALIDATED claim without measured data - and nothing noticed when
 * either was skipped.
 *
 * This is the thing that notices. It is deliberately narrow: the files a visitor reads, and literals
 * that assert state rather than copy. It does not scan the studios or the backend.
 */

const SCOPE = [
  "app/page.tsx",
  "components/CommandCenterWorkspace.tsx",
  "components/Navbar.tsx",
  "components/UserMenu.tsx",
  "components/PreviewNotice.tsx",
];

const SCOPE_DIRS = ["components/v2", "components/engineering"];

/** Literals that assert a state. A tier name, an id, a session, a lap segment. */
const CLAIM_PATTERNS: { name: string; pattern: RegExp; instead: string }[] = [
  {
    name: "tier written by hand",
    pattern: /state="[A-Z][A-Z_]{2,}"/,
    instead: "compute it from the data the card reads, or gate it with gateValidatedTier(raw, measuredBacked) from lib/v2/status.ts",
  },
  {
    name: "session id written by hand",
    pattern: /"sess-[a-z0-9-]+"/,
    instead: "read activeVehicleContext.telemetrySession, which neutralises the built-in default",
  },
  {
    name: "run, vehicle or fleet id written by hand",
    pattern: /"(RUN|VEH|FLEET)-[A-Za-z0-9-]+"/,
    instead: "read the id from the run or vehicle the surface is about, or say there is none",
  },
  {
    name: "session name written by hand",
    pattern: /"(Spa FP2[^"]*|Active Telemetry Session[^"]*)"/,
    instead: "read activeVehicleContext.session, or say no session is loaded",
  },
  {
    name: "lap segment written by hand",
    pattern: /"Lap \d[^"]*"/,
    instead: "read the lap the run recorded, or say there is no run",
  },
  {
    // A null the reader sees is absence. `?? 0` turns "the payload did not say" into "the answer is
    // zero": 0 of 0 checks passed, 0 channels, 0 calibrations. Scoped to a JSX expression because a
    // `?? 0` inside arithmetic (a counter, an index clamp, an SVG coordinate) never reaches a reader.
    name: "a missing number shown as zero",
    pattern: /\{[^}]*\?\?\s*0\b[^}]*\}/,
    instead: "render null as 'not reported' instead of defaulting the number to 0",
  },
  {
    // The same defect one word over: a state default that asserts an outcome the payload never
    // reported. UNVALIDATED is deliberately not in this list - it is the fail-closed word, and a
    // surface that shows it has claimed nothing.
    name: "a state word defaulted in",
    pattern:
      /(\|\||\?\?)\s*"(WITHIN_LIMITS|HEALTHY|APPROVED|SYNCED|MEASURED|VALIDATED|STREAMING|IDLE|PENDING|SIMULATED|ESTIMATED|DEGRADED|FAILED|WARNING|VERIFIED|NOT_RUN|PROPOSED)"/,
    instead: "let the state be null and render it as 'not reported', or read it from the payload",
  },
  {
    // A confidence is a number. 0.95 typed into a provenance popover reads as a computed figure.
    name: "confidence written by hand",
    pattern: /confidence:\s*(0|1)(\.\d+)?\s*[,}]/,
    instead: "read the confidence the payload reported, or leave it out",
  },
  {
    // An audit trail that names a version, a solver or a backend the payload never mentioned.
    name: "solver, backend or model version written by hand",
    pattern: /\b(modelVersion|backend|solver):\s*"[^"]+"/,
    instead: "read it from the payload that produced the value, or pass null and let the popover say not reported",
  },
];

/**
 * Known literals that are not being fixed yet. Every entry needs a reason and the thing that removes
 * it: an allowlist without reasons is a way of forgetting, an allowlist with them is a debt register.
 */
const KNOWN: { file: string; match: string; reason: string }[] = [
  {
    file: "components/engineering/DecisionLoopCockpit.tsx",
    match: "RUN-001844",
    reason:
      "a fabricated run record in a component no page mounts; remove the entry when the component is deleted or wired to a real run",
  },
  {
    file: "components/engineering/ParameterTrustMap.tsx",
    match: "FLEET-GT3-2026",
    reason: "the /parameter-trust page's starting fleet id; remove when that page reads a real fleet",
  },
  {
    file: "components/engineering/ParameterTrustMap.tsx",
    match: "RUN-000183",
    reason: "a hardcoded entity link on /parameter-trust; remove when that page reads real entities",
  },
  {
    file: "components/engineering/ParameterTrustMap.tsx",
    match: "VEH-GT3-02",
    reason: "a hardcoded vehicle entity on /parameter-trust; remove when that page reads real entities",
  },
  {
    file: "components/engineering/ParameterTrustMap.tsx",
    match: "VEH-GT3-03",
    reason: "a hardcoded vehicle entity on /parameter-trust; remove when that page reads real entities",
  },
  {
    file: "components/engineering/ParameterTrustMap.tsx",
    match: "VEH-GT3-04",
    reason: "a hardcoded vehicle entity on /parameter-trust; remove when that page reads real entities",
  },
  {
    file: "components/engineering/ParameterTrustMap.tsx",
    match: "conflicts_count ?? 0",
    reason:
      "the /parameter-trust conflict counter reads 0 before that page has a trust assessment; it belongs to the same page as the fabricated entities above",
  },
  {
    file: "components/engineering/BlindCalibrationView.tsx",
    match: "outcome_statistics",
    reason:
      "the blind-calibration counts on /blind default to 0 while the summary loads; that page is not in this sweep and its numbers need the same treatment, one surface at a time",
  },
  {
    file: "components/engineering/BlindCalibrationView.tsx",
    match: "eligible_sample_size ?? 0",
    reason: "sample size behind the Brier score on /blind; same page, same follow-up as the counts above",
  },
  {
    file: "components/engineering/BlindCalibrationView.tsx",
    match: "history?.evaluations.length ?? 0",
    reason: "'showing N of M' on /blind before the history loads; same page, same follow-up",
  },
];

function scopeFiles(): string[] {
  const files = [...SCOPE];
  for (const dir of SCOPE_DIRS) {
    const { readdirSync } = require("node:fs") as typeof import("node:fs");
    for (const entry of readdirSync(path.resolve(process.cwd(), dir))) {
      if (entry.endsWith(".tsx") || entry.endsWith(".ts")) files.push(`${dir}/${entry}`);
    }
  }
  return files;
}

/**
 * Blank out comments, keeping the line count so a reported line number still points at the real line.
 *
 * A block comment's continuation lines start with none of the usual markers - that is the whole point
 * of a block comment - so a line-by-line "does this line start with //" check reads the middle of one
 * as code. It flagged exactly that on #650's merge ref: a continuation line of a comment quoting
 * "Spa FP2 Engineering Investigation" was reported as a hand-written literal. Tracking the comment
 * state across lines is a dozen lines and needs no parser.
 */
export function stripComments(source: string): string {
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

function hits() {
  const found: { file: string; line: number; name: string; text: string; instead: string }[] = [];
  for (const file of scopeFiles()) {
    let source: string;
    try {
      source = readFileSync(path.resolve(process.cwd(), file), "utf8");
    } catch {
      continue;
    }
    stripComments(source)
      .split("\n")
      .forEach((line, index) => {
        const trimmed = line.trim();
        if (!trimmed) return;
        for (const { name, pattern, instead } of CLAIM_PATTERNS) {
          if (pattern.test(line)) {
            found.push({ file, line: index + 1, name, text: trimmed.slice(0, 120), instead });
          }
        }
      });
  }
  return found;
}

describe("a claim on the landing page is read, not typed in", () => {
  it("finds no literal state outside the known list", () => {
    const found = hits();
    const unexplained = found.filter(
      (hit) => !KNOWN.some((known) => known.file === hit.file && hit.text.includes(known.match))
    );
    expect(
      unexplained,
      unexplained.length === 0
        ? ""
        : unexplained
            .map(
              (hit) =>
                `${hit.file}:${hit.line} has a ${hit.name}: ${hit.text}\n  Instead: ${hit.instead}.`
            )
            .join("\n\n")
    ).toEqual([]);
  });

  it("keeps the known list honest: every entry still matches a real line", () => {
    const found = hits();
    const stale = KNOWN.filter(
      (known) => !found.some((hit) => hit.file === known.file && hit.text.includes(known.match))
    );
    expect(
      stale.map((known) => `${known.file} no longer contains ${known.match}: delete the allowlist entry`),
      "a stale allowlist entry hides the next literal of the same shape"
    ).toEqual([]);
  });
});

describe("the scan's comment handling", () => {
  it("ignores a literal anywhere in a block comment, not only on its first line", () => {
    const source = [
      "const a = 1;",
      "/* the session line used to read",
      '   "Spa FP2 Engineering Investigation" as if it were real. */',
      'const b = <span state="MEASURED">x</span>;',
    ].join("\n");
    const stripped = stripComments(source);
    expect(stripped).not.toContain("Spa FP2");
    expect(stripped).toContain('state="MEASURED"');
  });

  it("keeps the line count, so a reported line still points at the real one", () => {
    const source = ["a", "/* one", "two", "three */", "b"].join("\n");
    expect(stripComments(source).split("\n")).toHaveLength(5);
  });

  it("strips a line comment to the end of its line only", () => {
    const source = ['// "sess-live"', 'const c = 2;'].join("\n");
    const stripped = stripComments(source);
    expect(stripped).not.toContain("sess-live");
    expect(stripped).toContain("const c = 2;");
  });
});
