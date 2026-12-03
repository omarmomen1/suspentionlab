import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

import { cornerLoadsAt, type FullCarLoadParams, type FullCarSeries } from "../lib/v2/phase4";

/**
 * /full-car used to print "Total mass 1200 kg" beside static corner loads that
 * came out at 3335 N each. Four of those sum to 13340 N, which is 1360 kg at
 * 9.81, so the panel read as a contradiction. The loads were right: 1200 kg is
 * the sprung mass and the loads also carry 40 kg of unsprung mass per corner.
 * The panel now states both, and this keeps them consistent with the solver's
 * own static-load formula.
 */
const G = 9.81;

function params(over: Partial<FullCarLoadParams> = {}): FullCarLoadParams {
  return { m_s: 1200, m_uf: 40, m_ur: 40, a: 1.3, b: 1.3, k_tf: 250000, k_tr: 250000, ...over };
}

function series(n = 3): FullCarSeries {
  const zeros = () => Array.from({ length: n }, () => 0);
  return {
    time: Array.from({ length: n }, (_, i) => i * 0.01),
    z_ufl: zeros(), z_ufr: zeros(), z_url: zeros(), z_urr: zeros(),
    z_rfl: zeros(), z_rfr: zeros(), z_rrl: zeros(), z_rrr: zeros(),
  };
}

describe("/full-car mass and static corner loads", () => {
  it("states the sprung mass and the total mass the loads imply", () => {
    const p = params();
    const total = p.m_s + 2 * p.m_uf + 2 * p.m_ur;
    expect(total).toBe(1360);
    const c = cornerLoadsAt(series(), p, 0);
    expect(c).not.toBeNull();
    const fourCorners = 2 * c!.staticFrontN + 2 * c!.staticRearN;
    expect(fourCorners).toBeCloseTo(total * G, 6);
  });

  it("matches the 3335 N the page prints for the default car", () => {
    const c = cornerLoadsAt(series(), params(), 0)!;
    expect(Math.round(c.staticFrontN)).toBe(3335);
    expect(Math.round(c.staticRearN)).toBe(3335);
  });

  it("keeps the loads consistent with a front-biased distribution", () => {
    const p = params({ a: 1.0, b: 1.6 });
    const c = cornerLoadsAt(series(), p, 0)!;
    const frontShare = c.staticFrontN / (c.staticFrontN + c.staticRearN);
    const expected = (p.m_s * (p.b / (2 * (p.a + p.b))) + p.m_uf) / ((p.m_s / 2) + p.m_uf + p.m_ur);
    expect(frontShare).toBeCloseTo(expected, 9);
    expect(c.staticFrontN).toBeGreaterThan(c.staticRearN);
  });

  it("labels the mass row as sprung and shows the total beside it", () => {
    const src = readFileSync(path.resolve(process.cwd(), "app/full-car/page.tsx"), "utf8");
    expect(src).toContain('label: "Sprung mass"');
    expect(src).toContain('label: "Total mass (incl. unsprung)"');
    expect(src).not.toContain('label: "Total mass", value: String(params.m_s)');
    expect(src).toContain("params.m_s + 2 * params.m_uf + 2 * params.m_ur");
  });
});
