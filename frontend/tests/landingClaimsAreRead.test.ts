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
    pattern: /"(RUN|VEH|FLEET|DEC)-[A-Za-z0-9-]+"/,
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
    // zero": 0 of 0 checks passed, 0 channels, 0 calibrations. `|| 0` is the same defect and was the
    // one spelling this pattern could not see - the header's validation badge printed "(0%)" for a
    // correlation the payload had never reported. Scoped to a JSX expression because a default inside
    // arithmetic (a counter, an index clamp, an SVG coordinate) never reaches a reader, and decimals
    // are excluded so a form's `parseFloat(x) || 0.001` step size is not read as a claim.
    name: "a missing number shown as zero",
    pattern: /\{[^}]*(\?\?|\|\|)\s*0(?![\d.])[^}]*\}/,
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
  {
    // The `||` default one branch over: `x ? value : "SYNCED"` prints a state the payload never
    // reported whenever x is absent. "WITHIN_LIMITS" for a travel figure nobody sent and "SYNCED"
    // for a frequency nobody identified were both written this way. Only words that claim something
    // are listed: the fail-closed ones (UNVALIDATED, NOT_RUN, DATA_UNAVAILABLE) assert nothing, and a
    // ternary that falls back to one of those is the shape this guard wants. The `? ` needs its space
    // so an optional property in a type annotation (`onStatusChange?:`) is not read as a ternary.
    name: "a positive state word as the fallback",
    pattern:
      /\?\s[^\n]*:\s*"(WITHIN_LIMITS|HEALTHY|SYNCED|APPROVED|VALIDATED|MEASURED|STREAMING|VERIFIED)"/,
    instead: "fall back to null and render 'not reported', or to a word that claims nothing",
  },
  {
    // A hash is either the one the payload returned or it is the card vouching for itself.
    // "canonical-hash-verified" was a params_hash on the decision card: not a digest, a sentence.
    name: "a hash claimed by hand",
    pattern: /\b(params_hash|result_hash|canonicalHash|geometry_hash|input_sha256):\s*"[^"]*"/,
    instead: "pass the hash the payload returned, or null so the card shows none",
  },
  {
    // An envelope the check never used. "Travel < 50mm" sat in the envelope tile's footer as the
    // limit the tile had been measured against; nothing on that path reads a travel limit.
    name: "a limit stated by hand",
    pattern: /(&lt;|&gt;|<|>)\s*\d+\s*mm\b/,
    instead: "read the limit the check reported, or say no check ran",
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
    file: "components/engineering/DecisionLoopCockpit.tsx",
    match: '"DEC-12"',
    reason:
      "the same fabricated record's decision id, in the same component no page mounts; remove with the run-id entry above",
  },
  {
    file: "components/engineering/ParameterTrustMap.tsx",
    match: '"DEC-12"',
    reason:
      "the /parameter-trust page's starting decision id, beside the fabricated entities above; remove when that page reads a real decision",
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
  {
    file: "components/engineering/ParameterTrustMap.tsx",
    match: "boundary_crossings?.length || 0",
    reason:
      "a count on the /parameter-trust robustness panel that reads 0 before the payload arrives; same page and same follow-up as the fabricated entities above",
  },
  {
    file: "components/engineering/ParameterTrustMap.tsx",
    match: "reversal_scenarios?.length || 0",
    reason: "same panel and same follow-up as the boundary-crossing count above",
  },
  {
    file: "components/engineering/ParameterTrustMap.tsx",
    match: "dominant_uncertainties?.length || 0",
    reason: "same panel and same follow-up as the boundary-crossing count above",
  },
  {
    file: "components/engineering/ParameterTrustMap.tsx",
    match: "voi_prioritizations?.length || 0",
    reason: "same panel and same follow-up as the boundary-crossing count above",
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

export interface ClaimHit {
  file: string;
  line: number;
  name: string;
  text: string;
  instead: string;
}

/**
 * Scan one file's source for the claim patterns.
 *
 * Exported so the guard can be pointed at the shapes that actually reached production (HISTORICAL
 * below). A pattern nobody has ever watched fire is a comment, not a guard: the class below shipped
 * in six places because each pattern here was written from a reading of the code rather than from a
 * line it had caught.
 */
export function scanSource(file: string, source: string): ClaimHit[] {
  const found: ClaimHit[] = [];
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
  return found;
}

function hits(): ClaimHit[] {
  const found: ClaimHit[] = [];
  for (const file of scopeFiles()) {
    let source: string;
    try {
      source = readFileSync(path.resolve(process.cwd(), file), "utf8");
    } catch {
      continue;
    }
    found.push(...scanSource(file, source));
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

/**
 * The shapes that reached production on 13 December, copied verbatim out of the code that shipped
 * them, each paired with the pattern that has to catch it. This is the test the next one fails: a
 * pattern that stops matching one of these is a guard that has quietly stopped guarding, and a
 * pattern added here without a line it catches is not added at all.
 */
const HISTORICAL: { shape: string; line: string; caught: string }[] = [
  {
    shape: "a confidence typed into a provenance popover",
    line: "                      confidence: 0.95,",
    caught: "confidence written by hand",
  },
  {
    shape: "a DAQ version typed into a provenance popover",
    line: '                      modelVersion: "DAQ-v4.1",',
    caught: "solver, backend or model version written by hand",
  },
  {
    shape: "a numerics backend typed into a provenance popover",
    line: '                      backend: "NumPy Vectorized C-Extension",',
    caught: "solver, backend or model version written by hand",
  },
  {
    shape: "a telemetry state defaulted to IDLE",
    line: '                      result: healthData?.telemetry_freshness.status || "IDLE",',
    caught: "a state word defaulted in",
  },
  {
    shape: "an approval status defaulted to APPROVED",
    line: '                      approvalStatus: (kpiData.active_decision.status as any) || "APPROVED",',
    caught: "a state word defaulted in",
  },
  {
    shape: "a params hash that is a sentence rather than a digest",
    line: '                          params_hash: "canonical-hash-verified",',
    caught: "a hash claimed by hand",
  },
  {
    shape: "a twin frequency that reads SYNCED when nothing was identified",
    line: '                  {healthData?.digital_twin_health.identified_freq_hz ? `${healthData.digital_twin_health.identified_freq_hz} Hz` : "SYNCED"}',
    caught: "a positive state word as the fallback",
  },
  {
    shape: "an envelope that reads WITHIN_LIMITS when no travel figure arrived",
    line: '                  {healthData?.operating_envelope.travel_utilization_pct ? `${healthData.operating_envelope.travel_utilization_pct}% Used` : "WITHIN_LIMITS"}',
    caught: "a positive state word as the fallback",
  },
  {
    shape: "a calibration count shown as zero before any twin answered",
    line: '                  {healthData?.digital_twin_health.calibration_count ?? 0} Calibrations',
    caught: "a missing number shown as zero",
  },
  {
    shape: "a validation score shown as zero percent when the payload had none",
    line: '                score={healthData?.validation_health.correlation_pct || 0}',
    caught: "a missing number shown as zero",
  },
  {
    shape: "a travel limit the check never used",
    line: '                <span className="text-zinc-400">Travel &lt; 50mm</span>',
    caught: "a limit stated by hand",
  },
  {
    shape: "an evidence graph rooted on a decision id no database holds",
    line: '    return { type: "EngineeringDecision", id: "DEC-P3K1-01" };',
    caught: "run, vehicle or fleet id written by hand",
  },
];

describe("the guard catches the shapes that reached production", () => {
  for (const { shape, line, caught } of HISTORICAL) {
    it(`flags ${shape}`, () => {
      const found = scanSource("components/Fixture.tsx", line);
      expect(found.map((hit) => hit.name)).toContain(caught);
    });
  }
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
