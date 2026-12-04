/**
 * The half car's hop rows must never claim a front/rear split the physics does
 * not have, and must never print 0.00 Hz for a hop that exists.
 */
import { describe, it, expect } from "vitest";
import fs from "fs";
import { hopRows } from "../lib/halfCarHop";

/** A symmetric pitch plane: both axles move in both hop modes. */
const SYMMETRIC = {
  f_n_uf: 13.216421981576888,
  f_n_ur: 13.242216977038545,
  hop_label_split: "phase",
  hop_modes: [
    { f_hz: 13.216421981576888, character: "out_of_phase", front_share: 0.5, rear_share: 0.5 },
    { f_hz: 13.242216977038545, character: "in_phase", front_share: 0.5, rear_share: 0.5 },
  ],
};

/** An asymmetric car: the mode shapes favour one axle, so front/rear is real. */
const ASYMMETRIC = {
  f_n_uf: 13.250037748269662,
  f_n_ur: 13.207089773477056,
  hop_label_split: "front_rear",
  hop_modes: [
    { f_hz: 13.207089773477056, character: "rear", front_share: 0.238, rear_share: 0.762 },
    { f_hz: 13.250037748269662, character: "front", front_share: 0.762, rear_share: 0.238 },
  ],
};

describe("hopRows", () => {
  it("a symmetric car reports both hop modes by phase, never a front/rear split", () => {
    const rows = hopRows(SYMMETRIC);
    expect(rows).toHaveLength(2);
    expect(rows.map((r) => r.label)).toEqual(["Hop mode, out of phase", "Hop mode, in phase"]);
    expect(rows.map((r) => r.value)).toEqual(["13.22", "13.24"]);
    expect(rows.some((r) => /front|rear/i.test(r.label))).toBe(false);
  });

  it("never shows 0.00 for a hop, on any shape of payload", () => {
    for (const payload of [SYMMETRIC, ASYMMETRIC]) {
      for (const row of hopRows(payload)) expect(row.value).not.toBe("0.00");
      for (const row of hopRows(payload, { short: true })) expect(row.value).not.toBe("0.00");
    }
  });

  it("the 50/50 car on equal springs, the case that used to print Rear hop 0.00 Hz", () => {
    // The backend used to return f_n_ur = 0.0 here while a real hop sat at 13.24 Hz.
    const legacyShape = { f_n_uf: 13.216421981576888, f_n_ur: 0, hop_label_split: "phase", hop_modes: SYMMETRIC.hop_modes };
    const rows = hopRows(legacyShape, { short: true });
    expect(rows).toHaveLength(2);
    expect(rows.map((r) => r.label)).toEqual(["Hop, out of phase", "Hop, in phase"]);
  });

  it("an asymmetric car keeps the front/rear labels it earned", () => {
    expect(hopRows(ASYMMETRIC).map((r) => r.label)).toEqual(["Front wheel-hop frequency", "Rear wheel-hop frequency"]);
    expect(hopRows(ASYMMETRIC, { short: true }).map((r) => r.label)).toEqual(["Front hop", "Rear hop"]);
    expect(hopRows(ASYMMETRIC).map((r) => r.value)).toEqual(["13.25", "13.21"]);
  });

  it("drops a hop the run did not resolve instead of printing a number for it", () => {
    expect(hopRows({ f_n_uf: 13.25, f_n_ur: 0, hop_label_split: "front_rear" })).toHaveLength(1);
    expect(hopRows({ f_n_uf: 0, f_n_ur: 0, hop_label_split: "front_rear" })).toHaveLength(0);
    expect(hopRows({ hop_label_split: "phase", hop_modes: [] })).toHaveLength(0);
    expect(hopRows(null)).toHaveLength(0);
  });

  it("the page uses this module for both the cockpit rows and the eigenvalue panel", () => {
    const page = fs.readFileSync(new URL("../app/half-car/page.tsx", import.meta.url), "utf8");
    expect(page).toContain("hopRows(r)");
    expect(page).toContain("hopRows(r, { short: true })");
    expect(page).not.toContain("r.f_n_uf.toFixed");
    expect(page).not.toContain("r.f_n_ur.toFixed");
  });
});
