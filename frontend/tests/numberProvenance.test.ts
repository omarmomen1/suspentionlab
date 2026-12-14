import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import {
  NUMBER_PROVENANCE_VALUES,
  PROVENANCE_LABEL,
  PROVENANCE_TONE,
  assumedDefault,
  derived,
  keysCarriedBy,
  userInput,
} from "../lib/numberProvenance";

const repoRoot = path.resolve(process.cwd(), "..");
const truthRegistry = readFileSync(
  path.resolve(repoRoot, "src/suspensionlab/apexsim/truth_registry.py"),
  "utf8",
);
const controls = readFileSync(
  path.resolve(process.cwd(), "components/sim/ParameterControls.tsx"),
  "utf8",
);
const qcarPage = readFileSync(path.resolve(process.cwd(), "app/quarter-car/page.tsx"), "utf8");
const handlingPage = readFileSync(path.resolve(process.cwd(), "app/handling/page.tsx"), "utf8");
const fullCarPage = readFileSync(path.resolve(process.cwd(), "app/full-car/page.tsx"), "utf8");
const qcarParams = readFileSync(path.resolve(process.cwd(), "lib/qcarParams.ts"), "utf8");
const cockpitCard = readFileSync(path.resolve(process.cwd(), "components/studio/CockpitCard.tsx"), "utf8");
const badge = readFileSync(path.resolve(process.cwd(), "components/sim/ProvenanceBadge.tsx"), "utf8");

/** The member names of `class Provenance(str, Enum)` in truth_registry.py. */
function truthRegistryMembers(): string[] {
  const after = truthRegistry.split("class Provenance(str, Enum):")[1] ?? "";
  const members: string[] = [];
  for (const line of after.split("\n").slice(1)) {
    const member = line.match(/^ {4}([A-Z_]+) = "/);
    if (member) {
      members.push(member[1]);
      continue;
    }
    // A comment or blank line inside the enum is fine; the next top-level
    // definition ends it.
    if (line.trim() !== "" && !line.startsWith(" ") && !line.startsWith("#")) break;
  }
  return members;
}

describe("one provenance vocabulary, not two", () => {
  it("mirrors every member of truth_registry.Provenance and invents none", () => {
    const python = truthRegistryMembers();
    expect(python.length).toBeGreaterThanOrEqual(6);
    expect([...NUMBER_PROVENANCE_VALUES].sort()).toEqual([...python].sort());
  });

  it("has a badge label and a tone for every value", () => {
    for (const value of NUMBER_PROVENANCE_VALUES) {
      expect(PROVENANCE_LABEL[value]).toBeTruthy();
      expect(PROVENANCE_TONE[value]).toBeTruthy();
    }
  });

  it("carries the reason with the kind", () => {
    expect(assumedDefault("because")).toEqual({ kind: "ASSUMED_DEFAULT", reason: "because" });
    expect(userInput("because")).toEqual({ kind: "USER_INPUT", reason: "because" });
    expect(derived("because")).toEqual({ kind: "DERIVED", reason: "because" });
  });
});

describe("the input rail can show where a number came from", () => {
  it("renders a badge only when the page supplied a provenance", () => {
    expect(controls).toContain("{provenance && (");
    expect(controls).toContain("<ProvenanceBadge");
    expect(controls).toContain("testId={`provenance-${id}`}");
    expect(controls).toContain("reason={provenanceReason}");
  });

  it("puts the reason on the element, not only the badge word", () => {
    expect(badge).toMatch(/title=\{reason \?/);
  });
});

describe("quarter-car labels what it can and claims nothing it cannot", () => {
  it("badges the six core inputs", () => {
    for (const key of ["m_s", "m_u", "k_s", "c", "k_t", "MR"]) {
      expect(qcarPage).toContain(`{...paramProps("${key}")}`);
    }
  });

  it("names the preset that replaced the values", () => {
    expect(qcarPage).toContain("loaded from the");
    expect(qcarPage).toContain("preset, an example vehicle rather than your car");
  });

  it("states the class-typical masses behind the default", () => {
    expect(qcarParams).toContain("QCAR_DEFAULT_ORIGIN_REASON");
    expect(qcarParams).toContain("corner_mass.py");
  });

  it("never calls a typed or default input measured", () => {
    expect(qcarPage).not.toContain('"MEASURED"');
  });
});

describe("handling labels what it can and claims nothing it cannot", () => {
  it("badges every editable vehicle input", () => {
    for (const key of ["v_init_kph", "K_spring_f", "K_spring_r", "K_arb_f", "K_arb_r", "tw_f", "tw_r", "m", "h_cg"]) {
      expect(handlingPage).toContain(`{...paramProps("${key}")}`);
    }
  });

  it("stops calling a workspace-vehicle value an assumption", () => {
    expect(handlingPage).toContain("markFromUserRecord");
    expect(handlingPage).toContain("taken from your vehicle");
  });

  it("never calls a typed or default input measured", () => {
    expect(handlingPage).not.toContain('"MEASURED"');
  });
});

describe("the 7-DOF full-car page labels its numbers like the other studios", () => {
  it("badges every editable vehicle input", () => {
    for (const key of [
      "m_s", "I_x", "I_y", "L", "weight_dist",
      "m_uf", "k_sf", "c_f", "k_arb_f", "tw_f",
      "m_ur", "k_sr", "c_r", "k_arb_r", "tw_r",
      "speed_kph", "p_amp",
    ]) {
      expect(fullCarPage).toContain(`{...paramProps("${key}")}`);
    }
  });

  it("records a saved setup as the source of the values", () => {
    expect(fullCarPage).toContain("loaded from your saved setup");
    expect(fullCarPage).toContain("markFromUserRecord");
  });

  it("records a preset as an example rather than the user's car", () => {
    expect(fullCarPage).toContain("example preset");
    expect(fullCarPage).toContain("markAssumed");
  });

  it("never calls a typed or default input measured", () => {
    expect(fullCarPage).not.toContain('"MEASURED"');
  });
});

describe("result readouts say they are derived", () => {
  it("badges all four cockpit numbers on the quarter car as DERIVED", () => {
    for (const id of ["qcar.number.sprung_fn", "qcar.number.sprung_zeta", "qcar.number.rms_body_accel_wk", "qcar.number.peak_susp_travel"]) {
      expect(qcarPage).toContain(`{ id: "${id}", provenance: "DERIVED"`);
    }
    expect(qcarParams).toContain("QCAR_OUTPUT_ORIGIN_REASON");
    expect(qcarParams).toMatch(/nothing in this card is a measurement/);
  });

  it("renders the badge in the cockpit only when the page supplied an origin", () => {
    expect(cockpitCard).toContain("{n.provenance ? (");
    expect(cockpitCard).toContain("testId={`provenance-${n.id}`}");
  });

  it("badges the handling roll distribution as computed here", () => {
    expect(handlingPage).toContain('testId="provenance-roll-distribution"');
    expect(handlingPage).toMatch(/computed here from the spring and ARB rates below/);
  });

  it("puts the reason on the badge element, not only the badge word", () => {
    expect(badge).toContain("title={reason ?");
  });
});

describe("a loaded setup only claims the fields it actually carried", () => {
  it("excludes keys the record did not carry", () => {
    // A profile saved before a field existed carries the older set only. The missing keys
    // keep their default, and a default is not the user's own number.
    const carried = keysCarriedBy({ m_s: 1298, I_x: 480 }, ["m_s", "I_x", "k_arb_f", "tw_f"]);
    expect(carried).toEqual(["m_s", "I_x"]);
  });

  it("counts a carried zero as carried, because zero is a value the user saved", () => {
    expect(keysCarriedBy({ c_f: 0 }, ["c_f"])).toEqual(["c_f"]);
  });

  it("treats a null field as not carried", () => {
    expect(keysCarriedBy({ c_f: null }, ["c_f"])).toEqual([]);
  });

  it("returns nothing for a record that is absent", () => {
    expect(keysCarriedBy(undefined, ["m_s"])).toEqual([]);
    expect(keysCarriedBy(null, ["m_s"])).toEqual([]);
  });

  it("returns every key for a complete record", () => {
    const keys = ["m_s", "I_x", "k_arb_f"] as const;
    expect(keysCarriedBy({ m_s: 1, I_x: 2, k_arb_f: 3 }, keys)).toEqual([...keys]);
  });

  it("is what the full-car Garage load marks from, so a partial profile cannot badge a default YOURS", () => {
    const page = readFileSync(path.resolve(process.cwd(), "app/full-car/page.tsx"), "utf8");
    expect(page).toContain("keysCarriedBy(data.params, FULL_CAR_KEYS)");
    expect(page).not.toContain("for (const key of FULL_CAR_KEYS) {\n            fieldOrigin.markFromUserRecord");
  });

  it("is what the handling workspace seed marks from, so a vehicle with no mass cannot badge a default YOURS", () => {
    const page = readFileSync(path.resolve(process.cwd(), "app/handling/page.tsx"), "utf8");
    // The seed now runs through lib/handlingDraft.ts, which reports which fields it actually set.
    // The page may only badge the fields in that report, so a vehicle that carries no mass cannot
    // turn the page's own default into the reader's number. The field list is built through a guard
    // that skips anything that is not a finite number.
    expect(page).toContain("applyVehicleSeed(");
    expect(page).toContain("for (const change of seed.changed)");
    expect(page).toContain('if (typeof value === "number" && Number.isFinite(value)) fields.push');
    expect(page).not.toContain('["m", workspaceVehicle.mass_kg]');
  });
});
