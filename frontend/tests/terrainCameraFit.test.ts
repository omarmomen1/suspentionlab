/**
 * The terrain panel drew its track at a fixed distance and a fixed 45-degree azimuth, so a flat
 * circuit filled a third of a wide frame and sat in a letterbox of its own making: measured at the
 * panel's real canvas (889 x 418 px at a 1440 viewport) a 1.8:1 plan view covered 36% of the width
 * with 31% empty either side.
 *
 * The fit is now solved from the track's own projected box: the azimuth puts the long axis across
 * the frame and the distance is bisected until the binding axis is 86% covered. These tests pin the
 * properties that matter, not the exact pixels: the track uses the frame, and nothing is cropped.
 */
import { describe, expect, it } from "vitest";

import { fitCamera, principalAngle, TERRAIN_FILL } from "../components/v2/instruments/TerrainElevation3D";

function loop(aspect: number, n = 400): Float32Array {
  const out: number[] = [];
  for (let i = 0; i < n; i++) {
    const t = (i / n) * Math.PI * 2;
    const wobble = 1 + 0.18 * Math.sin(3 * t) + 0.07 * Math.sin(5 * t);
    out.push(1000 * Math.cos(t) * wobble, 0, (1000 / aspect) * Math.sin(t) * wobble);
  }
  return new Float32Array(out);
}

/** The panel's real canvas: 889 x 418 px at a 1440 viewport. */
const PANEL_ASPECT = 889 / 418;

describe("the terrain camera fits the track to the frame", () => {
  for (const aspect of [1.0, 1.8, 2.5]) {
    it(`fills the binding axis for a ${aspect}:1 plan view, and crops nothing`, () => {
      const fit = fitCamera(loop(aspect), PANEL_ASPECT);
      const binding = Math.max(fit.fillX, fit.fillY);
      expect(binding).toBeGreaterThan(TERRAIN_FILL - 0.02);
      expect(binding).toBeLessThan(TERRAIN_FILL + 0.02);
      // Nothing is cut off: both axes stay inside the frame.
      expect(fit.fillX).toBeLessThan(1);
      expect(fit.fillY).toBeLessThan(1);
    });
  }

  it("uses the width for a plan view that is longer than it is tall", () => {
    const fit = fitCamera(loop(1.8), PANEL_ASPECT);
    // Before the fit this was 0.36.
    expect(fit.fillX).toBeGreaterThan(0.8);
  });

  it("leaves a round track with side margins rather than cropping it", () => {
    const fit = fitCamera(loop(1.0), PANEL_ASPECT);
    expect(fit.fillY).toBeGreaterThan(0.8);
    // A circle in a 2.1:1 frame cannot fill the width without being cut, so it must not try.
    expect(fit.fillX).toBeLessThan(0.7);
  });

  it("looks along the track's short axis, so the long axis runs across the frame", () => {
    const pts = loop(1.8);
    const fit = fitCamera(pts, PANEL_ASPECT);
    const theta = principalAngle(pts);
    const long: [number, number] = [Math.cos(theta), Math.sin(theta)];
    const view: [number, number] = [fit.position[0] - fit.target[0], fit.position[2] - fit.target[2]];
    const len = Math.hypot(view[0], view[1]) || 1;
    // The view direction is perpendicular to the long axis: their dot product is ~0.
    expect(Math.abs((view[0] / len) * long[0] + (view[1] / len) * long[1])).toBeLessThan(0.05);
  });

  it("gives the ground plane enough room to reach the frame's edges", () => {
    const fit = fitCamera(loop(1.8), PANEL_ASPECT);
    const distance = Math.hypot(fit.position[0] - fit.target[0], fit.position[2] - fit.target[2]);
    expect(fit.gridSize).toBeGreaterThan(distance);
  });
});
