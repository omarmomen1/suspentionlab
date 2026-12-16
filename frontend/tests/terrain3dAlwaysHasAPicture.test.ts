/**
 * The terrain panel rendered its readout and nothing else when the run carried no elevation
 * profile - a circuit other than Spa, elevation switched off, or a trace whose z is constant. The
 * panel then had no picture and no reason, and a visitor on such a default saw an empty panel where
 * a 3D view is advertised.
 *
 * The scene is the track's plan view with an optional lift, so it can be drawn for every circuit:
 * flat when there is no elevation, with a line saying so. This asserts the mounted state rather than
 * the canvas, because the canvas needs WebGL and this harness renders in node.
 */
import { describe, expect, it } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

(globalThis as any).React = React;

import TerrainElevation3D from "../components/v2/instruments/TerrainElevation3D";

const h = React.createElement;
const trace = (z: number[]) => ({
  s_m: [0, 10, 20],
  x_m: [0, 5, 10],
  y_m: [0, 5, 0],
  z_m: z,
});

describe("the terrain panel draws a picture for every circuit", () => {
  it("mounts the 3D view for a flat trace, with a line saying why it is flat", () => {
    const html = renderToStaticMarkup(h(TerrainElevation3D, { trace: trace([0, 0, 0]) }));
    expect(html).toContain('data-testid="terrain-3d"');
    expect(html).toContain('data-testid="terrain-no-elevation"');
    expect(html).toContain("turn on Include Elevation and run again");
    // The control is named for what it does; Spa is named as a fact about the circuit, not a label.
    expect(html).not.toContain("Include Elevation (Spa)");
    // Nothing is exaggerated when the ribbon is flat, so no vertical scale is claimed.
    expect(html).not.toContain('data-testid="terrain-exaggeration"');
    // And the panel does not open with a status word that reads as a failure.
    expect(html).not.toContain("Not available");
  });

  it("mounts the 3D view for a trace with no z channel at all", () => {
    const html = renderToStaticMarkup(h(TerrainElevation3D, { trace: { s_m: [0, 10, 20], x_m: [0, 5, 10], y_m: [0, 5, 0] } }));
    expect(html).toContain('data-testid="terrain-3d"');
    expect(html).toContain('data-testid="terrain-no-elevation"');
  });

  it("does not claim anything about elevation when the trace carries one", () => {
    const html = renderToStaticMarkup(h(TerrainElevation3D, { trace: trace([418, 424, 419]) }));
    expect(html).toContain('data-testid="terrain-3d"');
    expect(html).not.toContain('data-testid="terrain-no-elevation"');
    expect(html).toContain('data-testid="terrain-exaggeration"');
  });

  it("still says nothing it cannot draw when there is no plan view at all", () => {
    const html = renderToStaticMarkup(h(TerrainElevation3D, { trace: { z_m: [0, 0, 0] } }));
    expect(html).not.toContain('data-testid="terrain-3d"');
    expect(html).toContain("Not available");
  });
});
