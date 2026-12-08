/**
 * Edge detection for a grid sweep's winning cell.
 *
 * The sweep returns the lowest objective value it solved on the grid it was
 * given. When that cell sits on the boundary of the grid, the answer is a
 * bound, not a valley: the minimum may be one step outside the range. The
 * existing page caveat ("the lowest point on the grid you solved, not a proven
 * global optimum") is true of every sweep and does not say that.
 *
 * This module answers the narrower question: is the winning cell on the edge,
 * on which axis, and on which side.
 */

export type AxisSide = "low" | "high";

export interface AxisEdge {
  axis: "x" | "y";
  /** Axis name as the page shows it, e.g. "Spring Rate (ks) [N/m]". */
  label: string;
  side: AxisSide;
  /** The bound the winning cell sits on. */
  value: number;
  /** The opposite end of the solved range. */
  opposite: number;
}

export interface GridEdgeOptimum {
  onEdge: boolean;
  edges: AxisEdge[];
  /** Empty when the winning cell is interior. */
  message: string;
}

export interface GridEdgeOptimumInput {
  /** X coordinates as the sweep returns them: a flat list or a row-major mesh. */
  x: Array<number | number[]> | undefined | null;
  /** Y coordinates, same shape rules as x. */
  y: Array<number | number[]> | undefined | null;
  /** X coordinate of the winning cell (the sweep's min_x). */
  minX: number | undefined | null;
  /** Y coordinate of the winning cell (the sweep's min_y). */
  minY: number | undefined | null;
  xLabel: string;
  yLabel: string;
}

const nf = (v: number): string =>
  new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(v);

const flatten = (v: Array<number | number[]> | undefined | null): number[] => {
  if (!Array.isArray(v)) return [];
  const out: number[] = [];
  for (const item of v) {
    if (Array.isArray(item)) {
      for (const n of item) if (Number.isFinite(n)) out.push(n);
    } else if (Number.isFinite(item)) {
      out.push(item);
    }
  }
  return out;
};

/**
 * Which side of the solved range a value sits on, if either.
 *
 * A value is on a bound when it matches that bound to within a millionth of the
 * range's span. The winning coordinate is copied from the same grid the bounds
 * come from, so exact equality is the usual case; the tolerance only absorbs
 * float noise from the response.
 */
const sideOf = (value: number, lo: number, hi: number): AxisSide | null => {
  const span = hi - lo;
  if (!(span > 0)) return null; // a grid with no spread has no edge to be on
  const tol = span * 1e-6;
  if (Math.abs(value - lo) <= tol) return "low";
  if (Math.abs(value - hi) <= tol) return "high";
  return null;
};

const phrase = (e: AxisEdge): string =>
  `${e.label} is at its ${e.side === "low" ? "lowest" : "highest"} solved value (${nf(e.value)})`;

const buildMessage = (edges: AxisEdge[]): string => {
  if (edges.length === 0) return "";
  if (edges.length === 1) {
    return (
      `The best point sits at the edge of the range: ${phrase(edges[0])}. ` +
      "The winning cell is on the boundary of the grid, not inside it, so a better point may lie outside the range that was swept."
    );
  }
  const [a, b] = edges;
  return (
    `The best point sits at a corner of the range: ${phrase(a)} and ${phrase(b)}. ` +
    "Both are on the boundary of the grid, so a better point may lie outside the range that was swept."
  );
};

/**
 * Detect whether the winning cell of a solved grid sits on the grid's boundary.
 * Returns `onEdge: false` and an empty message for an interior minimum, and for
 * responses that do not carry a usable grid.
 */
export function detectGridEdgeOptimum(input: GridEdgeOptimumInput): GridEdgeOptimum {
  const xs = flatten(input.x);
  const ys = flatten(input.y);
  const none: GridEdgeOptimum = { onEdge: false, edges: [], message: "" };
  if (xs.length === 0 || ys.length === 0) return none;
  if (typeof input.minX !== "number" || !Number.isFinite(input.minX)) return none;
  if (typeof input.minY !== "number" || !Number.isFinite(input.minY)) return none;

  const xLo = Math.min(...xs);
  const xHi = Math.max(...xs);
  const yLo = Math.min(...ys);
  const yHi = Math.max(...ys);

  const edges: AxisEdge[] = [];
  const xSide = sideOf(input.minX, xLo, xHi);
  if (xSide) {
    edges.push({
      axis: "x",
      label: input.xLabel,
      side: xSide,
      value: input.minX,
      opposite: xSide === "low" ? xHi : xLo,
    });
  }
  const ySide = sideOf(input.minY, yLo, yHi);
  if (ySide) {
    edges.push({
      axis: "y",
      label: input.yLabel,
      side: ySide,
      value: input.minY,
      opposite: ySide === "low" ? yHi : yLo,
    });
  }

  return { onEdge: edges.length > 0, edges, message: buildMessage(edges) };
}
