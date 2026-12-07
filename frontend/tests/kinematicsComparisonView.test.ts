import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";
import {
  hardpointDeltaRows,
  hardpointDeltaCount,
  provenanceRows,
} from "../lib/kinematicsComparisonView";

// Captured from suspensionlab.physics.kinematics.compare_kinematic_setups
// (two corner setups differing by TRO dX = +5 mm and UWO dY = +20 mm,
//  sweep -50..+50 mm, 33 steps). This is the payload the panel receives on
// /api/v1/kinematics/compare, not a hand-written fake.
const payloadPath = path.join(import.meta.dirname, "fixtures", "kinematicsComparisonRealPayload.json");
const payload = JSON.parse(fs.readFileSync(payloadPath, "utf8"));

describe("kinematics comparison panel view of the real compare payload", () => {
  it("counts the hardpoints the backend reported as moved", () => {
    expect(payload.hardpoint_deltas).toHaveLength(2);
    expect(hardpointDeltaCount(payload)).toBe(2);
  });

  it("names the moved hardpoints and carries the backend's mm deltas", () => {
    const rows = hardpointDeltaRows(payload);
    expect(rows.map((r) => r.hardpoint)).toEqual(["TRO", "UWO"]);

    const tro = rows[0];
    expect(tro.deltaX).toBeCloseTo(5, 6);
    expect(tro.deltaY).toBeCloseTo(0, 6);
    expect(tro.deltaZ).toBeCloseTo(0, 6);
    expect(tro.magnitude).toBeCloseTo(5, 6);

    const uwo = rows[1];
    expect(uwo.deltaY).toBeCloseTo(20, 6);
    expect(uwo.magnitude).toBeCloseTo(20, 6);
  });

  it("never yields a non-numeric delta, which is what broke the tab", () => {
    for (const row of hardpointDeltaRows(payload)) {
      for (const v of [row.deltaX, row.deltaY, row.deltaZ, row.magnitude]) {
        expect(typeof v).toBe("number");
        expect(Number.isFinite(v)).toBe(true);
      }
    }
  });

  it("reads provenance from the provenance object the backend sends", () => {
    const rows = provenanceRows(payload);
    const get = (label: string) => rows.find((r) => r.label === label)?.value;
    expect(get("Comparison ID")).toBe(payload.provenance.run_id);
    expect(get("Timestamp")).toBe(payload.provenance.timestamp);
    expect(get("Setup A Hash")).toBe(payload.provenance.geometry_hash_a);
    expect(get("Setup B Hash")).toBe(payload.provenance.geometry_hash_b);
    expect(get("Sweep Range")).toBe("[-50 mm, 50 mm]");
    expect(get("Evaluation Steps")).toBe("33 monotonic points");
    expect(get("Solver backend")).toBe("C++ (kinematics_core)");
    expect(rows.every((r) => r.value !== undefined && r.value !== "undefined" && r.value !== "")).toBe(true);
  });

  it("still renders an older record-keyed response instead of throwing", () => {
    const legacy = {
      hardpoint_deltas: { TRO: { delta_xyz: [5, 0, 0], distance_mm: 5, description: "moved" } },
      provenance: { z_min_mm: -50, z_max_mm: 50, n_steps: 33 },
    };
    const rows = hardpointDeltaRows(legacy as any);
    expect(rows).toHaveLength(1);
    expect(rows[0].hardpoint).toBe("TRO");
    expect(rows[0].magnitude).toBeCloseTo(5, 6);
    expect(provenanceRows(legacy as any).find((r) => r.label === "Comparison ID")?.value).toBe("not reported");
  });
});
