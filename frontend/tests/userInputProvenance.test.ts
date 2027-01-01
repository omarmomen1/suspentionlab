import { describe, it, expect } from "vitest";
import {
  applySetupOverridesToManifest,
  mapWorkspaceToApexSimOverrides,
  type VehicleTruthManifest,
} from "../lib/apexsimClient";
import { PROVENANCE_LABEL } from "../lib/numberProvenance";
import { readFileSync } from "node:fs";
import { join } from "node:path";

/**
 * Provenance follows where a value came from, and it never becomes a claim of measurement.
 *
 * The defect this pins: mapWorkspaceToApexSimOverrides only returned numbers, and the caller
 * stamped every one of them "workspace", so a value the owner supplied read as an assumed
 * default and no page could move off PROVISIONAL however good the owner's data was. The fix
 * stamps the owner's own car USER_INPUT.
 *
 * The second half is the part that matters more: USER_INPUT is a record of who supplied a
 * number, not evidence that it is right. It can never clear a PROVISIONAL status and it can
 * never produce a certified or measured tier.
 */

const base: VehicleTruthManifest = {
  vehicle_id: "veh-1",
  label: "Test car",
  tire_front_id: "t-f",
  tire_rear_id: "t-r",
  references: {},
  quantities: {
    mass_kg: { value: 1200, unit: "kg", provenance: "ASSUMED_DEFAULT", source_ref: "preset" },
    wheelbase_m: { value: 2.6, unit: "m", provenance: "ASSUMED_DEFAULT", source_ref: "preset" },
  },
} as VehicleTruthManifest;

const overrides = mapWorkspaceToApexSimOverrides(
  { id: "garage-car-7", mass_kg: 1180, wheelbase_m: 2.55 },
  null,
  true
);

describe("user-supplied values are user input, not assumed defaults", () => {
  it("stamps the owner's own car USER_INPUT", () => {
    const next = applySetupOverridesToManifest(base, overrides, "Workspace Vehicle", {
      mass_kg: "user",
      wheelbase_m: "user",
    });
    expect(next.quantities.mass_kg.provenance).toBe("USER_INPUT");
    expect(next.quantities.mass_kg.value).toBe(1180);
  });

  it("still stamps the built-in example ASSUMED_DEFAULT", () => {
    const next = applySetupOverridesToManifest(base, overrides, "Workspace Vehicle", {
      mass_kg: "workspace",
      wheelbase_m: "workspace",
    });
    expect(next.quantities.mass_kg.provenance).toBe("ASSUMED_DEFAULT");
  });
});

describe("USER_INPUT is never a claim of measurement", () => {
  it("never writes a measured or certified provenance", () => {
    const next = applySetupOverridesToManifest(base, overrides, "Workspace Vehicle", {
      mass_kg: "user",
      wheelbase_m: "user",
    });
    for (const q of Object.values(next.quantities)) {
      expect(q.provenance).not.toBe("MEASURED");
      expect(q.provenance).not.toBe("CERTIFIED_MEASURED");
      expect(q.provenance).not.toBe("PUBLISHED_REF");
    }
  });

  it("leaves a quantity that was not overridden exactly as it was", () => {
    const withProvisional = {
      ...base,
      quantities: {
        ...base.quantities,
        spring_rate_front_n_per_m: {
          value: 40000,
          unit: "N/m",
          provenance: "PROVISIONAL",
          source_ref: "owner's measured spring",
        },
      },
    } as unknown as VehicleTruthManifest;
    const next = applySetupOverridesToManifest(withProvisional, overrides, "Workspace Vehicle", {
      mass_kg: "user",
      wheelbase_m: "user",
    });
    // A USER_INPUT override elsewhere cannot clear a PROVISIONAL status on another quantity.
    expect((next.quantities as Record<string, { provenance: string }>).spring_rate_front_n_per_m.provenance).toBe(
      "PROVISIONAL"
    );
  });

  it("labels the badge as unverified rather than as the owner's verified number", () => {
    expect(PROVENANCE_LABEL.USER_INPUT.toLowerCase()).toContain("unverified");
    expect(PROVENANCE_LABEL.USER_INPUT.toLowerCase()).not.toContain("measured");
  });
});

describe("the wiring that carries the origin", () => {
  const page = readFileSync(join(process.cwd(), "app", "apexsim", "page.tsx"), "utf8");
  const rail = readFileSync(
    join(process.cwd(), "components", "apexsim", "SetupControlRail.tsx"),
    "utf8"
  );

  it("the page uses the origin it is handed instead of stamping everything workspace", () => {
    expect(page).toContain('origin ?? "workspace"');
    expect(page).not.toMatch(/for \(const key of Object\.keys\(batch\)\) next\[key\] = "workspace";/);
  });

  it("the rail decides owner-supplied from the vehicle, not from a constant", () => {
    expect(rail).toContain("DEFAULT_VEHICLE_ID");
    expect(rail).toContain("ownerSupplied");
  });
});
