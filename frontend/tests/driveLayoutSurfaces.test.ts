import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";

import {
  DRIVE_LAYOUT_SURFACES,
  applyDriveToManifest,
  driveLayoutLabel,
  driveLayoutLine,
  type DriveLayout,
} from "../lib/driveLayout";
import { apexsimVehiclePayload, type VehicleTruthManifest } from "../lib/apexsimClient";
import { driveLayoutRows } from "../components/apexsim/DriveLayoutNotice";

/**
 * Every page that takes a vehicle says what it does about drive layout.
 *
 * The defect: the manifest carried 35 quantities and not one said which axle the engine drives, so
 * the lap engine applied a rear-drive traction limit to every car and no page said anything. A
 * cornering run on an all-wheel-drive car and the same car with its drive force set to zero came
 * back identical, which is the right answer for steady-state lateral grip and the wrong answer for
 * a reader, because nothing said which of the two they were looking at.
 *
 * This file holds the two rules from lib/driveLayout.ts: a page that reads a layout says what it
 * changes and what it must not, and a page that does not read one says so.
 */

const APP = path.resolve(__dirname, "..", "app");

/** Pages that take a vehicle: they read the workspace vehicle, or the ApexSim manifest. */
function pagesThatTakeAVehicle(): string[] {
  return fs
    .readdirSync(APP, { withFileTypes: true })
    .filter((d) => d.isDirectory() && fs.existsSync(path.join(APP, d.name, "page.tsx")))
    .filter((d) => {
      const src = fs.readFileSync(path.join(APP, d.name, "page.tsx"), "utf8");
      return /WorkspaceContext|useWorkspace|apexsimClient|VehicleTruthManifest/.test(src);
    })
    .map((d) => d.name)
    .sort();
}

describe("every vehicle page states its drive-layout position", () => {
  it("covers every page that takes a vehicle", () => {
    const pages = pagesThatTakeAVehicle();
    // The list is not empty and contains the page the defect surfaced on.
    expect(pages).toContain("apexsim");
    expect(pages.length).toBeGreaterThan(5);
    const missing = pages.filter((p) => !(p in DRIVE_LAYOUT_SURFACES));
    expect(missing).toEqual([]);
  });

  it("does not claim a page that takes no vehicle", () => {
    const pages = new Set(pagesThatTakeAVehicle());
    const extra = Object.keys(DRIVE_LAYOUT_SURFACES).filter((p) => !pages.has(p));
    expect(extra).toEqual([]);
  });

  it("gives every page a sentence that says something", () => {
    for (const [page, note] of Object.entries(DRIVE_LAYOUT_SURFACES)) {
      expect(note.line.length, page).toBeGreaterThan(60);
    }
  });

  it("has the page that reads a layout say what it changes and what it must not", () => {
    const apex = DRIVE_LAYOUT_SURFACES.apexsim;
    expect(apex.uses).toBe(true);
    expect(apex.line).toMatch(/traction-limited exit/i);
    expect(apex.line).toMatch(/does not\s+move steady-state lateral grip/i);
  });

  it("has every other page say that it does not read one", () => {
    for (const [page, note] of Object.entries(DRIVE_LAYOUT_SURFACES)) {
      if (note.uses) continue;
      expect(note.line, page).toMatch(/does not read a drive layout/i);
    }
  });

  it("marks a page as reading a layout only when its code does", () => {
    for (const [page, note] of Object.entries(DRIVE_LAYOUT_SURFACES)) {
      const src = fs.readFileSync(path.join(APP, page, "page.tsx"), "utf8");
      const readsLayout = /driveLayout|applyDriveToManifest|DriveLayoutNotice/.test(src);
      expect(readsLayout, `${page} claims uses=${note.uses}`).toBe(note.uses);
    }
  });

  it("is rendered by the studio shell, not left in a comment", () => {
    const shell = fs.readFileSync(path.resolve(__dirname, "..", "components", "studio", "StudioShell.tsx"), "utf8");
    expect(shell).toContain("driveLayoutLine");
    expect(shell).toContain('data-testid="drive-layout-note"');
  });

  it("returns nothing for a page that takes no vehicle", () => {
    expect(driveLayoutLine("pricing")).toBeNull();
  });
});

describe("a layout the engineer states is their input, never a measurement", () => {
  const base = { vehicle_id: "v", label: "car", tire_front_id: "t", tire_rear_id: "t", references: {}, quantities: {} } as VehicleTruthManifest;

  it("stamps USER_INPUT", () => {
    const next = applyDriveToManifest(base, "AWD", 0.4);
    expect(next.drive?.layout).toBe("AWD");
    expect(next.drive?.provenance).toBe("USER_INPUT");
    expect(next.drive?.provenance).not.toBe("MEASURED");
  });

  it("sends no split for a single-axle car", () => {
    for (const layout of ["FWD", "RWD"] as DriveLayout[]) {
      expect(applyDriveToManifest(base, layout, 0.5).drive?.torque_split_front ?? null).toBeNull();
    }
  });

  it("sends the front share only when one was typed", () => {
    expect(applyDriveToManifest(base, "AWD", null).drive?.torque_split_front ?? null).toBeNull();
    const split = applyDriveToManifest(base, "AWD", 0.4).drive?.torque_split_front;
    expect(split?.value).toBe(0.4);
    expect(split?.unit).toBe("1");
  });

  it("leaves a manifest that states nothing without a drive spec", () => {
    expect(base.drive).toBeUndefined();
  });
});

describe("the request carries the car that was described", () => {
  const manifest = { vehicle_id: "v", label: "car", tire_front_id: "t", tire_rear_id: "t", references: {}, quantities: {} } as VehicleTruthManifest;

  it("names the preset when nothing changed", () => {
    expect(apexsimVehiclePayload(manifest, {}, false, "preset-gt3-1300kg")).toEqual({
      preset_id: "preset-gt3-1300kg",
    });
  });

  it("sends the manifest when a drive layout was chosen, even with no numeric override", () => {
    const payload = apexsimVehiclePayload(manifest, {}, true, "preset-gt3-1300kg");
    expect("manifest" in payload).toBe(true);
  });

  it("sends the manifest when a number was overridden", () => {
    expect("manifest" in apexsimVehiclePayload(manifest, { mass_kg: 1200 }, false, "p")).toBe(true);
  });
});

describe("the run's own words are what the page shows", () => {
  const basis = {
    layout: "AWD" as const,
    provenance: "USER_INPUT",
    source_ref: "stated in the ApexSim setup rail",
    torque_split_front: 0.4,
    traction_allocation: "the drive force is split 40% front / 60% rear",
    changes: "which axle's remaining grip limits the drive force a corner can take",
    does_not_change: "steady-state lateral grip and balance",
    not_modelled: "power-on balance",
  };

  it("reads the layout, the split and all three statements out of the run", () => {
    const rows = driveLayoutRows(basis);
    expect(rows.map((r) => r.label)).toEqual(["Drive layout", "Traction limit"]);
    expect(rows[0].value).toContain("All-wheel drive");
    expect(rows[1].value).toBe(basis.traction_allocation);
  });

  it("shows nothing before a run rather than inventing an allocation", () => {
    expect(driveLayoutRows(null)).toEqual([]);
    expect(driveLayoutRows(undefined)).toEqual([]);
  });

  it("labels a manifest layout for the number rows", () => {
    expect(driveLayoutLabel({ layout: "AWD", provenance: "USER_INPUT", torque_split_front: null })).toContain(
      "split not stated"
    );
    expect(driveLayoutLabel({ layout: "RWD", provenance: "ASSUMED_DEFAULT" })).toBe("Rear-wheel drive");
    expect(driveLayoutLabel(null)).toBeNull();
  });
});
