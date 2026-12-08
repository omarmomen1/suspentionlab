import { describe, expect, it } from "vitest";

import { detectGridEdgeOptimum } from "../lib/gridEdgeOptimum";

/**
 * The sweep returns a regular mesh: X[i][j] holds the x coordinate and Y[i][j]
 * the y coordinate of the cell at (i, j), plus the coordinate of the winning
 * cell as min_x / min_y. These fixtures are that shape, at the size the page
 * actually runs (20 x 20 by default).
 */
const axis = (lo: number, hi: number, n = 20): number[] =>
  Array.from({ length: n }, (_, i) => lo + ((hi - lo) * i) / (n - 1));

/** Row-major mesh, as numpy.meshgrid(...).tolist() produces it. */
const mesh = (xs: number[], ys: number[]): number[][] => ys.map(() => xs.slice());

const X = axis(1000, 10000);
const Y = axis(400, 1600);

const base = {
  x: mesh(X, Y),
  y: X.map(() => Y),
  xLabel: "Spring Rate (ks) [N/m]",
  yLabel: "Damping (c) [Ns/m]",
};

describe("grid edge optimum", () => {
  it("reports nothing when the winning cell is inside the grid", () => {
    const r = detectGridEdgeOptimum({ ...base, minX: X[6], minY: Y[7] });
    expect(r.onEdge).toBe(false);
    expect(r.edges).toEqual([]);
    expect(r.message).toBe("");
  });

  it("reports the low edge on one axis", () => {
    const r = detectGridEdgeOptimum({ ...base, minX: X[0], minY: Y[7] });
    expect(r.onEdge).toBe(true);
    expect(r.edges).toHaveLength(1);
    expect(r.edges[0]).toMatchObject({ axis: "x", side: "low", value: 1000, opposite: 10000 });
    expect(r.message).toContain("sits at the edge of the range");
    expect(r.message).toContain("Spring Rate (ks) [N/m] is at its lowest solved value (1,000)");
    expect(r.message).toContain("a better point may lie outside the range");
  });

  it("reports the high edge on one axis", () => {
    const r = detectGridEdgeOptimum({ ...base, minX: X[19], minY: Y[7] });
    expect(r.onEdge).toBe(true);
    expect(r.edges[0]).toMatchObject({ axis: "x", side: "high", value: 10000, opposite: 1000 });
    expect(r.message).toContain("highest solved value (10,000)");
  });

  it("reports the low edge on the y axis", () => {
    const r = detectGridEdgeOptimum({ ...base, minX: X[6], minY: Y[0] });
    expect(r.edges).toHaveLength(1);
    expect(r.edges[0]).toMatchObject({ axis: "y", side: "low", value: 400 });
    expect(r.message).toContain("Damping (c) [Ns/m] is at its lowest solved value (400)");
  });

  it("reports a corner when both axes are on an edge", () => {
    const r = detectGridEdgeOptimum({ ...base, minX: X[0], minY: Y[0] });
    expect(r.onEdge).toBe(true);
    expect(r.edges.map((e) => `${e.axis}:${e.side}`)).toEqual(["x:low", "y:low"]);
    expect(r.message).toContain("sits at a corner of the range");
    expect(r.message).toContain("Both are on the boundary of the grid");
  });

  it("reports a corner when the two axes sit on opposite sides", () => {
    const r = detectGridEdgeOptimum({ ...base, minX: X[0], minY: Y[19] });
    expect(r.edges.map((e) => `${e.axis}:${e.side}`)).toEqual(["x:low", "y:high"]);
    expect(r.message).toContain("Damping (c) [Ns/m] is at its highest solved value (1,600)");
  });

  it("treats a bound within float noise of the winning cell as the edge", () => {
    const r = detectGridEdgeOptimum({ ...base, minX: X[0] + 1e-9, minY: Y[7] });
    expect(r.onEdge).toBe(true);
    expect(r.edges[0].side).toBe("low");
  });

  it("does not call a cell an edge when it is one grid step inside", () => {
    const r = detectGridEdgeOptimum({ ...base, minX: X[1], minY: Y[7] });
    expect(r.onEdge).toBe(false);
  });

  it("accepts flat coordinate lists", () => {
    const r = detectGridEdgeOptimum({ ...base, x: X, y: Y, minX: X[0], minY: Y[7] });
    expect(r.onEdge).toBe(true);
    expect(r.edges[0].axis).toBe("x");
  });

  it("says nothing when the response carries no usable grid or winner", () => {
    expect(detectGridEdgeOptimum({ ...base, x: undefined, y: undefined, minX: undefined, minY: undefined }).onEdge).toBe(false);
    expect(detectGridEdgeOptimum({ ...base, minX: Number.NaN, minY: Y[7] }).onEdge).toBe(false);
    // a degenerate grid has no spread, so no edge to be on
    expect(detectGridEdgeOptimum({ ...base, x: [[5, 5]], y: [[5, 5]], minX: 5, minY: 5 }).onEdge).toBe(false);
  });
});
