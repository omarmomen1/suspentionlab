import { describe, expect, it } from "vitest";
import fs from "node:fs";
import path from "node:path";

import { CHAMPIONSHIP_CIRCUITS, championshipCircuitFor } from "../lib/championshipCircuits";

const FRONTEND_ROOT = path.resolve(import.meta.dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(FRONTEND_ROOT, rel), "utf8");

/**
 * The radii the page prints beside a real corner's name have to be the published ones, and where
 * no published figure exists the radius has to say so.
 *
 * The published source is docs/EXTERNAL_BENCHMARK_VALIDATION.md section 6.1, which cites the FIA
 * Grade 1 circuit maps, the FIA / British GT cadastre, the FIA homologation dossier and SRO GT
 * World Challenge documentation. The numbers below are copied from that table, not from the page.
 */
const CITED: Record<string, Array<[string, number, "published" | "solver"]>> = {
  spa: [
    ["La Source", 32, "published"],
    ["Eau Rouge / Raidillon", 210, "published"],
    ["Les Combes", 95, "published"],
    ["Rivage (Bruxelles)", 58, "published"],
    ["Speaker's Corner", 125, "solver"],
    ["Pouhon (Double Gauche)", 220, "published"],
    ["Fagnes", 135, "solver"],
    ["Stavelot", 120, "published"],
    ["Paul Frere", 145, "solver"],
    ["Blanchimont", 650, "published"],
    ["Bus Stop Chicane", 28, "published"],
  ],
  silverstone: [
    ["Abbey", 205, "published"],
    ["Farm Curve", 280, "solver"],
    ["Arena (Village / The Loop)", 48, "published"],
    ["Aintree", 120, "solver"],
    ["Brooklands", 95, "published"],
    ["Luffield", 62, "published"],
    ["Woodcote", 220, "solver"],
    ["Copse", 195, "published"],
    ["Maggotts", 160, "published"],
    ["Becketts", 90, "published"],
    ["Chapel", 185, "solver"],
    ["Stowe", 145, "published"],
    ["Vale", 55, "solver"],
    ["Club", 55, "published"],
  ],
  monza: [
    ["Prima Variante (Rettifilo)", 22, "published"],
    ["Rettifilo exit", 42, "solver"],
    ["Curva Grande (Biassono)", 600, "published"],
    ["Variante della Roggia", 35, "published"],
    ["Curva di Lesmo 1", 125, "published"],
    ["Curva di Lesmo 2", 110, "published"],
    ["Serraglio", 950, "solver"],
    ["Variante Ascari", 95, "published"],
    ["Ascari Apex 2", 75, "published"],
    ["Ascari exit", 130, "solver"],
    ["Curva Parabolica (Alboreto)", 210, "published"],
  ],
};

/**
 * The solver's own track table, parsed out of lap_sim.py: (length, radius, banking, grade, sector)
 * per segment. This is the only place a corner's position and its un-published radii live.
 */
function solverSegments(key: string): Array<{ length: number; radius: number; sector: number }> {
  const src = fs.readFileSync(
    path.resolve(FRONTEND_ROOT, "../src/suspensionlab/physics/lap_sim.py"),
    "utf8"
  );
  const start = src.indexOf(`if track_key in ("${key}"`);
  expect(start, `no solver table for ${key}`).toBeGreaterThan(-1);
  const rest = src.slice(start);
  const nextBlock = rest.indexOf("elif track_key in (");
  const block = nextBlock > -1 ? rest.slice(0, nextBlock) : rest;

  const re = /\(\s*(-?[\d.]+),\s*(-?[\d.]+),\s*(-?[\d.]+),\s*(-?[\d.]+),\s*(\d+)\s*\)/g;
  const out: Array<{ length: number; radius: number; sector: number }> = [];
  let m: RegExpExecArray | null;
  while ((m = re.exec(block))) {
    out.push({ length: Number(m[1]), radius: Number(m[2]), sector: Number(m[5]) });
  }
  return out;
}

function solverCorners(key: string) {
  const segments = solverSegments(key);
  const out: Array<{ start: number; end: number; radius: number }> = [];
  let cum = 0;
  for (const s of segments) {
    if (s.radius !== 0) out.push({ start: cum, end: cum + s.length, radius: Math.abs(s.radius) });
    cum += s.length;
  }
  return out;
}

describe("championship circuit radii", () => {
  for (const [id, expected] of Object.entries(CITED)) {
    it(`${id} carries the right radius for every corner it names, and says where it came from`, () => {
      const circuit = championshipCircuitFor(id);
      expect(circuit).toBeDefined();
      const actual = circuit!.corners.map((c) => [c.name, c.radiusM, c.radiusFrom]);
      expect(actual).toEqual(expected);
    });
  }

  it("names every corner the solver drives", () => {
    // The map is a drawing of the solver's track. A missing label under-describes it.
    for (const id of ["spa", "silverstone", "monza"]) {
      const named = championshipCircuitFor(id)!.corners.map((c) => c.distM);
      const solver = solverCorners(id);
      for (const c of solver) {
        const covered = named.some((d) => d > c.start && d < c.end);
        // Spa's two Les Combes turns, Silverstone's Village / The Loop and Monza's chicanes are
        // named as one entry each where the published source groups them.
        if (!covered) {
          const mid = (c.start + c.end) / 2;
          const grouped = named.some((d) => Math.abs(d - mid) < 120);
          expect(grouped, `${id}: solver corner at ${Math.round(mid)} m is not named`).toBe(true);
        }
      }
    }
  });

  it("does not split a corner the source groups", () => {
    const names = championshipCircuitFor("spa")!.corners.map((c) => c.name);
    // Eau Rouge and Raidillon are one 210 m corner in the source, not a 160 m and a 140 m.
    expect(names).toContain("Eau Rouge / Raidillon");
    expect(names).not.toContain("Eau Rouge");
    expect(names).not.toContain("Raidillon");
  });

  it("does not carry the uncited figures the page used to show", () => {
    const byName = Object.fromEntries(
      championshipCircuitFor("spa")!.corners.map((c) => [c.name, c.radiusM])
    );
    expect(byName["La Source"]).not.toBe(35);
    expect(byName["Pouhon (Double Gauche)"]).not.toBe(115);
    expect(byName["Blanchimont"]).not.toBe(220);
    expect(byName["Rivage (Bruxelles)"]).not.toBe(42);
  });

  it("places each corner where the solver's own track table puts it", () => {
    expect(championshipCircuitFor("spa")!.corners.map((c) => c.distM)).toEqual([
      290, 990, 2195, 2750, 2900, 3150, 3440, 3985, 4365, 5110, 6345,
    ]);
    expect(championshipCircuitFor("silverstone")!.corners.map((c) => c.distM)).toEqual([
      410, 580, 765, 960, 1900, 2085, 2265, 2875, 3110, 3370, 3580, 4555, 5065, 5225,
    ]);
    expect(championshipCircuitFor("monza")!.corners.map((c) => c.distM)).toEqual([
      1185, 1230, 1595, 2015, 2425, 2750, 3230, 3695, 3810, 3935, 5150,
    ]);
  });

  it("splits the lap where the solver splits it, not where the page used to", () => {
    expect(championshipCircuitFor("spa")!.sectorBoundaries).toEqual([2130, 4460]);
    expect(championshipCircuitFor("silverstone")!.sectorBoundaries).toEqual([1820, 3670]);
    expect(championshipCircuitFor("monza")!.sectorBoundaries).toEqual([1920, 3640]);
  });

  for (const id of ["spa", "silverstone", "monza"]) {
    it(`${id}: every distance, sector boundary and solver radius is the solver's own`, () => {
      const segments = solverSegments(id);
      const circuit = championshipCircuitFor(id)!;

      const total = segments.reduce((a, s) => a + s.length, 0);
      expect(Math.round(total)).toBe(circuit.totalLengthM);

      const corners = solverCorners(id);
      for (const corner of circuit.corners) {
        const inside = corners.find((c) => corner.distM > c.start && corner.distM < c.end);
        expect(inside, `${corner.name} at ${corner.distM} m is not inside a solver corner`).toBeDefined();
        if (corner.radiusFrom === "solver") {
          // A solver-derived radius is the solver's radius, not a nearby number.
          expect(inside!.radius, `${corner.name} radius is not the solver's`).toBe(corner.radiusM);
        }
      }

      const changes: number[] = [];
      let cum = 0;
      let prev = segments[0].sector;
      for (const s of segments) {
        if (s.sector !== prev) {
          changes.push(Math.round(cum));
          prev = s.sector;
        }
        cum += s.length;
      }
      expect(changes).toEqual(circuit.sectorBoundaries);
    });
  }

  it("cites a publisher for every real circuit and claims none for the layout that is ours", () => {
    for (const id of ["spa", "silverstone", "monza"]) {
      expect(championshipCircuitFor(id)!.radiiSource.length).toBeGreaterThan(10);
    }
    // FSAE Michigan is not a real circuit: invented corner names, nothing to cite.
    expect(championshipCircuitFor("fsae_michigan")!.radiiSource).toBe("");
  });

  it("shows the citation on the page, for the circuits that have one", () => {
    const source = read("app/lap-sim/page.tsx");
    // The line renders from the circuit's own field, so a circuit with no source shows nothing
    // rather than an empty "Corner radii:" heading.
    expect(source).toContain("activeCircuit.radiiSource && (");
    expect(source).toContain('data-testid="lapsim-corner-radii-source"');
  });

  it("is the only place the radii are written", () => {
    const page = read("app/lap-sim/page.tsx");
    // The page still reads radiusM (it turns radii into curvature); it no longer states one.
    expect(page).not.toMatch(/radiusM:\s*\d/);
    expect(page).toContain("from \"../../lib/championshipCircuits\"");
  });
});
