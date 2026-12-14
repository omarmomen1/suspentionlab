/**
 * The circuits the lap-sim page offers, and where every number in this file comes from.
 *
 * Two sources, and nothing else:
 *
 * 1. RADII are the published figures tabulated in docs/EXTERNAL_BENCHMARK_VALIDATION.md
 *    section 6.1 ("Circuit Geometry Benchmark"), which cites the FIA Grade 1 circuit maps, the
 *    FIA Formula 1 / British GT circuit cadastre, the FIA Grade 1 homologation dossier and SRO GT
 *    World Challenge technical documentation.
 *
 *    Where the source groups corners the page used to split, the source wins: Eau Rouge and
 *    Raidillon are one 210 m corner, and the Arena complex (the page's Village / The Loop) is one
 *    48 m corner. Where the source gives a range, its endpoints are the two entries: Maggotts
 *    160 m and Becketts 90 m; Variante Ascari 95 m and its second apex 75 m. A corner the source
 *    does not state keeps its name and takes its radius from the solver's own table, marked
 *    `radiusFrom: "solver"`. The map is a drawing of what the solver drives, so it names every
 *    corner the solver has: a map with labels missing under-describes the thing it is drawing,
 *    which is the same error as an invented radius pointing the other way. The page must never
 *    present a solver-derived radius as published, so the provenance travels in the data.
 *
 * 2. DISTANCES AND SECTOR BOUNDARIES are derived, not measured, from the solver's own track table
 *    in src/suspensionlab/physics/lap_sim.py `_get_builtin_track_flat`: each corner's `distM` is
 *    the midpoint of its segment in that table, and each circuit's `sectorBoundaries` are the
 *    cumulative distances where that table's sector column changes. Both were previously made up
 *    on this page, and both are read by a reader as facts about the circuit: TrackMap places each
 *    named corner's marker by matching `distM` against the run's distance array, so a wrong
 *    distance puts a real corner's name at the wrong point on the map and always looks plausible.
 *
 *    Deriving them from the solver's table is not a survey claim. It makes the marker land on the
 *    corner the solver built, on the map the solver drew, which is the only thing a marker can
 *    honestly mean. Where the published radius and the solver's differ - Eau Rouge / Raidillon is
 *    210 m published and 280 m in the solver - the page shows the published radius and the marker
 *    still lands on the solver's corner.
 *
 * The FSAE Michigan layout is not a real circuit. Its corner names, radii, distances and sectors
 * are all ours, it claims no citation, and it is left as it was.
 */

export interface ChampionshipCircuitCorner {
  id: number;
  name: string;
  distM: number;
  radiusM: number;
  sign: 1 | -1;
  /**
   * Where this radius comes from. "published" when the cited set above states it for this
   * corner; "solver" when it comes from the solver's own segment table. The page must never
   * present a solver-derived radius as published, so the distinction is carried in the data
   * rather than remembered.
   */
  radiusFrom: "published" | "solver";
}

export interface ChampionshipCircuit {
  id: string;
  name: string;
  country: string;
  totalLengthM: number;
  /**
   * Where S1 ends and S2 ends, in metres. For the real circuits these are the solver's own sector
   * column; for the FSAE layout, which is ours, they are ours too.
   */
  sectorBoundaries: [number, number];
  description: string;
  /**
   * Who published the corner radii, as a sentence the page can show. Empty when the corners are
   * this file's own invention and there is nothing to cite.
   */
  radiiSource: string;
  corners: ChampionshipCircuitCorner[];
}

const SPA_RADII_SOURCE =
  "Corner radii: FIA Grade 1 circuit map and SRO GT World Challenge technical documentation.";

const SILVERSTONE_RADII_SOURCE =
  "Corner radii: FIA Formula 1 and British GT circuit cadastre.";

const MONZA_RADII_SOURCE =
  "Corner radii: FIA Grade 1 homologation dossier and Italian GT Championship documentation.";

export const CHAMPIONSHIP_CIRCUITS: ChampionshipCircuit[] = [
  {
    id: "spa",
    name: "Spa-Francorchamps",
    country: "Belgium",
    totalLengthM: 7004,
    // lap_sim.py: sector 2 begins at 2130 m (Les Combes), sector 3 at 4460 m (Blanchimont).
    sectorBoundaries: [2130, 4460],
    description: "High power & downforce: Raidillon compression, Kemmel straight, and Pouhon double apex.",
    radiiSource: SPA_RADII_SOURCE,
    corners: [
      { id: 1, name: "La Source", distM: 290, radiusM: 32, sign: 1, radiusFrom: "published" },
      // One corner, as the source gives it. The sign is Eau Rouge's, the direction the car first
      // turns; the pair is a left into a right and the net is what the geometry sees.
      { id: 2, name: "Eau Rouge / Raidillon", distM: 990, radiusM: 210, sign: -1, radiusFrom: "published" },
      { id: 3, name: "Les Combes", distM: 2195, radiusM: 95, sign: 1, radiusFrom: "published" },
      { id: 4, name: "Rivage (Bruxelles)", distM: 2750, radiusM: 58, sign: 1, radiusFrom: "published" },
      // Not in the cited set: the solver drives this corner, so it is named, with the solver's
      // own radius. Malmedy is a straight in the solver's table and is not a corner there.
      { id: 5, name: "Speaker's Corner", distM: 2900, radiusM: 125, sign: 1, radiusFrom: "solver" },
      { id: 6, name: "Pouhon (Double Gauche)", distM: 3150, radiusM: 220, sign: -1, radiusFrom: "published" },
      { id: 7, name: "Fagnes", distM: 3440, radiusM: 135, sign: 1, radiusFrom: "solver" },
      { id: 8, name: "Stavelot", distM: 3985, radiusM: 120, sign: 1, radiusFrom: "published" },
      { id: 9, name: "Paul Frere", distM: 4365, radiusM: 145, sign: 1, radiusFrom: "solver" },
      { id: 10, name: "Blanchimont", distM: 5110, radiusM: 650, sign: -1, radiusFrom: "published" },
      { id: 11, name: "Bus Stop Chicane", distM: 6345, radiusM: 28, sign: 1, radiusFrom: "published" },
    ],
  },
  {
    id: "silverstone",
    name: "Silverstone GP",
    country: "United Kingdom",
    totalLengthM: 5891,
    // lap_sim.py: sector 2 begins at 1820 m (Brooklands), sector 3 at 3670 m (Hangar Straight).
    sectorBoundaries: [1820, 3670],
    description: "High lateral aero load: Copse, Maggotts-Becketts-Chapel complex, and Stowe.",
    radiiSource: SILVERSTONE_RADII_SOURCE,
    corners: [
      { id: 1, name: "Abbey", distM: 410, radiusM: 205, sign: 1, radiusFrom: "published" },
      { id: 2, name: "Farm Curve", distM: 580, radiusM: 280, sign: -1, radiusFrom: "solver" },
      // The Arena complex (Village / The Loop): one entry, at the middle of the two segments the
      // solver gives that complex.
      { id: 3, name: "Arena (Village / The Loop)", distM: 765, radiusM: 48, sign: 1, radiusFrom: "published" },
      { id: 4, name: "Aintree", distM: 960, radiusM: 120, sign: 1, radiusFrom: "solver" },
      { id: 4, name: "Brooklands", distM: 1900, radiusM: 95, sign: -1, radiusFrom: "published" },
      { id: 5, name: "Luffield", distM: 2085, radiusM: 62, sign: 1, radiusFrom: "published" },
      { id: 6, name: "Woodcote", distM: 2265, radiusM: 220, sign: -1, radiusFrom: "solver" },
      { id: 6, name: "Copse", distM: 2875, radiusM: 195, sign: 1, radiusFrom: "published" },
      // The source states the complex as a 90-160 m range; its endpoints are the two entries.
      { id: 7, name: "Maggotts", distM: 3110, radiusM: 160, sign: -1, radiusFrom: "published" },
      { id: 8, name: "Becketts", distM: 3370, radiusM: 90, sign: 1, radiusFrom: "published" },
      { id: 9, name: "Chapel", distM: 3580, radiusM: 185, sign: -1, radiusFrom: "solver" },
      { id: 10, name: "Stowe", distM: 4555, radiusM: 145, sign: 1, radiusFrom: "published" },
      { id: 11, name: "Vale", distM: 5065, radiusM: 55, sign: -1, radiusFrom: "solver" },
      { id: 12, name: "Club", distM: 5225, radiusM: 55, sign: 1, radiusFrom: "published" },
    ],
  },
  {
    id: "monza",
    name: "Monza",
    country: "Italy",
    totalLengthM: 5793,
    // lap_sim.py: sector 2 begins at 1920 m (Roggia), sector 3 at 3640 m (Ascari).
    sectorBoundaries: [1920, 3640],
    description: "Temple of Speed: minimal aerodynamic drag, heavy chicane braking zones.",
    radiiSource: MONZA_RADII_SOURCE,
    corners: [
      // The Rettifilo chicane is one entry, at the middle of its two segments.
      { id: 1, name: "Prima Variante (Rettifilo)", distM: 1185, radiusM: 22, sign: 1, radiusFrom: "published" },
      { id: 2, name: "Rettifilo exit", distM: 1230, radiusM: 42, sign: -1, radiusFrom: "solver" },
      { id: 3, name: "Curva Grande (Biassono)", distM: 1595, radiusM: 600, sign: 1, radiusFrom: "published" },
      // The Roggia chicane is one entry, at the middle of its two segments.
      { id: 4, name: "Variante della Roggia", distM: 2015, radiusM: 35, sign: -1, radiusFrom: "published" },
      { id: 5, name: "Curva di Lesmo 1", distM: 2425, radiusM: 125, sign: 1, radiusFrom: "published" },
      { id: 6, name: "Curva di Lesmo 2", distM: 2750, radiusM: 110, sign: 1, radiusFrom: "published" },
      // The source states Ascari as a 75-95 m range; its endpoints are the two apexes.
      { id: 7, name: "Serraglio", distM: 3230, radiusM: 950, sign: -1, radiusFrom: "solver" },
      { id: 8, name: "Variante Ascari", distM: 3695, radiusM: 95, sign: -1, radiusFrom: "published" },
      { id: 9, name: "Ascari Apex 2", distM: 3810, radiusM: 75, sign: 1, radiusFrom: "published" },
      { id: 10, name: "Ascari exit", distM: 3935, radiusM: 130, sign: 1, radiusFrom: "solver" },
      { id: 9, name: "Curva Parabolica (Alboreto)", distM: 5150, radiusM: 210, sign: 1, radiusFrom: "published" },
    ],
  },
  {
    id: "fsae_michigan",
    name: "FSAE Michigan Endurance",
    country: "United States",
    totalLengthM: 1450,
    sectorBoundaries: [480, 980],
    description: "Formula SAE autocross: tight hairpins, rapid transient slaloms, mechanical grip dominance.",
    // Not a real circuit, and it does not claim to be one: the corner names, radii, distances and
    // sectors are all ours.
    radiiSource: "",
    corners: [
      { id: 1, name: "North Slalom Entry", distM: 120, radiusM: 22, sign: -1, radiusFrom: "solver" },
      { id: 2, name: "North Hairpin", distM: 280, radiusM: 14, sign: 1 , radiusFrom: "solver" },
      { id: 4, name: "Chicane 1", distM: 450, radiusM: 18, sign: -1 , radiusFrom: "solver" },
      { id: 6, name: "West Sweeper", distM: 620, radiusM: 38, sign: 1 , radiusFrom: "solver" },
      { id: 8, name: "Keyhole", distM: 810, radiusM: 16, sign: -1 , radiusFrom: "solver" },
      { id: 10, name: "South Hairpin", distM: 940, radiusM: 12, sign: 1 , radiusFrom: "solver" },
      { id: 12, name: "South Slalom", distM: 1180, radiusM: 20, sign: -1 , radiusFrom: "solver" },
      { id: 14, name: "Final 180 Carousel", distM: 1360, radiusM: 24, sign: 1 , radiusFrom: "solver" },
    ],
  },
];

/** The circuit with this id, or undefined when the id is not one of ours. */
export function championshipCircuitFor(id: string): ChampionshipCircuit | undefined {
  return CHAMPIONSHIP_CIRCUITS.find((c) => c.id === id);
}
