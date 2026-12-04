import { describe, expect, it } from "vitest";
import {
  STATIC_ALIGNMENT_NOTE,
  ZERO_ALIGNMENT,
  alignmentOfPreset,
  staticAlignmentText,
  withStaticAlignment,
} from "../lib/kinematicsStatic";

const gt3 = { static_camber_deg: -1.2, static_toe_deg: 0.0 };
const fsae = {};
const hp = { UWO: [-19, 660, 425], LWO: [0, 692, 235] };

describe("/kinematics static alignment", () => {
  it("a preset sets it and a missing entry is an explicit zero", () => {
    expect(alignmentOfPreset(gt3)).toEqual({ camber_deg: -1.2, toe_deg: 0 });
    expect(alignmentOfPreset(fsae)).toEqual(ZERO_ALIGNMENT);
    expect(alignmentOfPreset(undefined)).toEqual(ZERO_ALIGNMENT);
  });

  it("editing a hardpoint keeps the alignment: Solve, Setup B and Compare all send -1.2", () => {
    const align = alignmentOfPreset(gt3);
    const edited = { ...hp, LWO: [0, 697, 235] }; // the page's hardpoint edit does not touch `align`
    const solveBody = withStaticAlignment(edited, align);
    const compareBody = { setup_a: { hardpoints: withStaticAlignment(edited, align) }, setup_b: { hardpoints: withStaticAlignment(hp, align) } };
    expect(solveBody.static_camber_deg).toBe(-1.2);
    expect(compareBody.setup_a.hardpoints.static_camber_deg).toBe(-1.2);
    expect(compareBody.setup_b.hardpoints.static_camber_deg).toBe(-1.2);
    expect(solveBody.LWO).toEqual([0, 697, 235]);
  });

  it("does not mutate the hardpoints it is given", () => {
    const before = JSON.stringify(hp);
    withStaticAlignment(hp, alignmentOfPreset(gt3));
    expect(JSON.stringify(hp)).toBe(before);
  });

  it("states what it does and what the sensitivity call cannot carry", () => {
    expect(staticAlignmentText(alignmentOfPreset(gt3))).toBe("camber -1.20 deg, toe +0.00 deg");
    expect(STATIC_ALIGNMENT_NOTE).toMatch(/kept when you edit/i);
    expect(STATIC_ALIGNMENT_NOTE).toMatch(/sensitivity/i);
  });
});
