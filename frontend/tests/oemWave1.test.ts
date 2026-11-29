/**
 * SL-01 regression: no frontend request URL may ever contain a doubled
 * `/api/v1/api/` prefix, whatever NEXT_PUBLIC_API_URL is set to.
 */
import { describe, expect, it } from "vitest";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

import { normalizeApiUrl } from "../lib/api";

const DOUBLED = ["", "api", "v1", "api", ""].join("/"); // built from parts: keeps this file clean

const BASES = [
  "",
  "https://suspensionlab-api.vercel.app",
  "https://suspensionlab-api.vercel.app/",
  "https://suspensionlab-api.vercel.app/api",
  "https://suspensionlab-api.vercel.app/api/v1",
];

const PATHS = [
  "/health",
  "/api/v1/health",
  "/api/v1/api-keys/",
  "/api/v1/profiles/",
  "/api/v2/apexsim/presets",
  "/api/v2/apexsim/simulate",
  "/api/v2/apexsim/telemetry/diagnose",
  "api/v2/apexsim/compare",
];

describe("normalizeApiUrl", () => {
  for (const base of BASES) {
    for (const path of PATHS) {
      it(`${base || "(same origin)"} + ${path}`, () => {
        const url = normalizeApiUrl(path, base);
        expect(url).not.toContain(DOUBLED);
        expect(url).not.toMatch(/\/api\/v\d+\/api\//);
        // The v2 path must survive intact
        if (path.includes("/api/v2/")) {
          expect(url).toContain("/api/v2/");
        }
      });
    }
  }
});

function sourceFiles(dir: string, acc: string[] = []): string[] {
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    const st = statSync(full);
    if (st.isDirectory()) {
      if (entry === "node_modules" || entry === "tests") continue;
      sourceFiles(full, acc);
    } else if (/\.(ts|tsx)$/.test(entry)) {
      acc.push(full);
    }
  }
  return acc;
}

describe("frontend client sweep", () => {
  it("no source literal builds a doubled /api/v1/api/ path", () => {
    const offenders: string[] = [];
    for (const dir of ["lib", "app", "components", "hooks", "contexts"]) {
      for (const file of sourceFiles(join(__dirname, "..", dir))) {
        const text = readFileSync(file, "utf8");
        if (text.includes(DOUBLED)) offenders.push(file);
      }
    }
    expect(offenders).toEqual([]);
  });

  it("apexsimClient routes every call through the single APEXSIM_PREFIX", () => {
    const text = readFileSync(join(__dirname, "..", "lib", "apexsimClient.ts"), "utf8");
    expect(text).toContain('const APEXSIM_PREFIX = "/api/v2/apexsim";');
    expect(text).not.toMatch(/["'`]\/api\/v2\/apexsim\//);
    const calls = text.match(/apiJson<[^>]*>\(\s*`\$\{APEXSIM_PREFIX\}/g) ?? [];
    expect(calls.length).toBe(6);
  });
});

import { deriveTelemetryCorrelationPct } from "../lib/telemetryCorrelation";
import { formatQuarterCarCompletionToast } from "../lib/quarterCarToast";

describe("SL-05 telemetry correlation is never faked", () => {
  it("returns null when there is no uploaded telemetry correlation", () => {
    expect(deriveTelemetryCorrelationPct(undefined)).toBeNull();
    expect(deriveTelemetryCorrelationPct(null)).toBeNull();
    expect(deriveTelemetryCorrelationPct(Number.NaN)).toBeNull();
  });
  it("returns the real correlation percentage when one exists", () => {
    expect(deriveTelemetryCorrelationPct(0.562)).toBe(56);
    expect(deriveTelemetryCorrelationPct(0.9)).toBe(90);
  });
});

describe("SL-08 quarter-car completion toast", () => {
  it("reports the same f_n_s / zeta_s the KPI panel renders", () => {
    const toast = formatQuarterCarCompletionToast({ f_n_s: 1.234, zeta_s: 0.3214 });
    expect(toast.type).toBe("success");
    expect(toast.message).toContain("1.23 Hz");
    expect(toast.message).toContain("0.321");
  });
  it("names the missing field instead of inventing a value", () => {
    const toast = formatQuarterCarCompletionToast({ time: [], z_s: [] });
    expect(toast.type).toBe("info");
    expect(toast.message).toContain("f_n_s");
    expect(toast.message).toContain("zeta_s");
    expect(toast.message).not.toMatch(/\d+\.\d+ Hz/);
  });
});
