import { describe, expect, it } from "vitest";
import {
  frontRollShare,
  handlingSetupB,
  handlingSolverParams,
  massSweep,
  massSweepRange,
  type HandlingPageParams,
} from "../lib/handlingRequests";

const car: HandlingPageParams = {
  m: 1320, m_uf: 75, m_ur: 75, h_cg: 0.42, K_spring_f: 30000, K_spring_r: 30000, K_arb_f: 20000, K_arb_r: 10000,
  tw_f: 1.6, tw_r: 1.6, C_l: 1.65, C_d: 0.3, frontal_area: 2.2, tire_coeffs: { pCx1: 1.6 },
};

describe("/handling Setup A and Setup B are one car", () => {
  const a: any = handlingSolverParams(car);
  const b: any = handlingSetupB(car);

  it("B differs from A only in the anti-roll bars and the roll split they imply", () => {
    const changed = Object.keys(a).filter((k) => JSON.stringify(a[k]) !== JSON.stringify(b[k])).sort();
    expect(changed).toEqual(["K_arb_f", "K_arb_r", "roll_dist"]);
  });

  it("B carries A's mass, CG, springs, track and tyres", () => {
    // Aero is not on this payload at all: physics/vehicle_aero.py owns it and the
    // response reports the figure the run used.
    for (const k of ["m", "h_cg", "K_spring_f", "K_spring_r", "tw_f", "tw_r", "tire_coeffs"]) {
      expect(b[k]).toEqual(a[k]);
    }
    expect(b.m).toBe(1320);
  });

  it("B's roll split follows from its own springs and bars", () => {
    expect(b.roll_dist).toBeCloseTo(frontRollShare({ ...car, K_arb_f: b.K_arb_f, K_arb_r: b.K_arb_r }), 12);
    // the old hardcoded 0.62 did not match its own bars (0.589)
    expect(b.roll_dist).toBeCloseTo(0.5887, 3);
    expect(b.roll_dist).toBeGreaterThan(a.roll_dist);
  });

  it("stays a stiffer-front-bar setup when the user edits A's bars", () => {
    const b2: any = handlingSetupB({ ...car, K_arb_f: 5000, K_arb_r: 1000 });
    expect(b2.K_arb_f).toBeGreaterThan(5000);
    expect(b2.K_arb_r).toBeGreaterThanOrEqual(0);
  });
});

describe("/handling sends unsprung mass per axle, and only the total mass moves it", () => {
  it("sends the page's own per-axle figures, unchanged by the car's total mass", () => {
    const heavy: any = handlingSolverParams({ ...car, m: 1600 });
    const light: any = handlingSolverParams({ ...car, m: 900 });

    expect(heavy.m_uf).toBe(75);
    expect(light.m_uf).toBe(75);
    expect(heavy.m_ur).toBe(75);
    expect(light.m_ur).toBe(75);
    expect(heavy.m).toBe(1600);
    expect(light.m).toBe(900);
  });

  it("keeps the unsprung mass fixed across the mass sweep", async () => {
    const seen: any[] = [];
    await massSweep(
      async (params) => {
        seen.push(params);
        return { diagram: { kus_linear_deg_per_g: 1, ay_peak_g: 1.1, limiting_axle: "FRONT" } };
      },
      car,
      [1000, 1200],
    );

    expect(seen.map((p) => p.m)).toEqual([1000, 1200]);
    for (const p of seen) {
      expect(p.m_uf).toBe(75);
      expect(p.m_ur).toBe(75);
    }
  });
});

describe("/handling sweep sends the page's own car", () => {
  it("sends the car and its tyres, and leaves aero to the figure that owns it", () => {
    const p: any = handlingSolverParams(car);
    expect(p.m).toBe(1320);
    expect(p.h_cg).toBe(0.42);
    expect(p.tire_coeffs).toEqual({ pCx1: 1.6 });
    // The page used to send C_l 1.65 / C_d 0.3 / 2.2 m2 of its own. The figure in
    // physics/vehicle_aero.py is now the only source, and the response says which.
    expect(p.C_l).toBeUndefined();
    expect(p.C_d).toBeUndefined();
    expect(p.frontal_area).toBeUndefined();
  });

  it("mass sweep builds one car per mass and holds everything else", async () => {
    const seen: any[] = [];
    const pts = await massSweep(
      async (params) => {
        seen.push(params);
        return { diagram: { kus_linear_deg_per_g: (params as any).m / 1000, ay_peak_g: 1.1, limiting_axle: "FRONT" } };
      },
      car,
      [1000, 1250, 1500],
    );
    expect(seen.map((s) => s.m)).toEqual([1000, 1250, 1500]);
    for (const s of seen) {
      // Aero is the figure's, not the sweep's: every point runs the same figure.
      expect(s.C_l).toBeUndefined();
      expect(s.K_arb_f).toBe(20000);
      expect(s.h_cg).toBe(0.42);
    }
    expect(pts.map((x) => x.kus_linear_deg_per_g)).toEqual([1, 1.25, 1.5]);
  });

  it("one sweep is one run: the first point opens it and the rest carry its id together", async () => {
    const calls: { m: number; runId?: string | null }[] = [];
    let inFlight = 0;
    let maxInFlight = 0;

    const pts = await massSweep(
      async (params, runId) => {
        calls.push({ m: (params as any).m, runId });
        inFlight += 1;
        maxInFlight = Math.max(maxInFlight, inFlight);
        await new Promise((r) => setTimeout(r, 5));
        inFlight -= 1;
        return {
          diagram: { kus_linear_deg_per_g: (params as any).m / 1000, ay_peak_g: 1.1, limiting_axle: "FRONT" },
          run_id: (params as any).m === 1000 ? "run-sweep" : null,
        };
      },
      car,
      [1000, 1250, 1500, 1750],
    );

    expect(calls[0]).toEqual({ m: 1000, runId: null });
    expect(calls.slice(1).map((c) => c.runId)).toEqual(["run-sweep", "run-sweep", "run-sweep"]);
    expect(maxInFlight).toBeGreaterThan(1);
    expect(pts.map((p) => p.kus_linear_deg_per_g)).toEqual([1, 1.25, 1.5, 1.75]);
  });

  it("mass range brackets the car on screen, not a fixed 1000-1500 kg", () => {
    expect(massSweepRange(295)[0]).toBeLessThan(295);
    expect(massSweepRange(295)[1]).toBeGreaterThan(295);
    expect(massSweepRange(295)[1]).toBeLessThan(400);
  });
});
