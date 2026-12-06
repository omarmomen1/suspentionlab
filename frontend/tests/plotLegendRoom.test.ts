import { describe, expect, it } from "vitest";
import {
  DARK_BASE,
  LEGEND_AXIS_BAND,
  LEGEND_BOTTOM_PAD,
  LEGEND_ROW_HEIGHT,
  darkLayout,
  legendBottomMargin,
  legendRowCount,
  withLegendRoom,
} from "../components/sim/theme";

const CHAR = 6.6;
const TWO_LONG = ["Front Axle Utilization μ_f", "Rear Axle Utilization μ_r"];

describe("legendRowCount", () => {
  it("wraps two long entries onto two rows in a narrow plot", () => {
    expect(legendRowCount(TWO_LONG, 370, CHAR)).toBe(2);
  });

  it("keeps the same two entries on one row when the plot is wide", () => {
    expect(legendRowCount(TWO_LONG, 900, CHAR)).toBe(1);
  });

  it("gives every entry its own row when the plot is narrower than one entry", () => {
    const four = ["Outer Front Fz", "Inner Front Fz", "Outer Rear Fz", "Inner Rear Fz"];
    expect(legendRowCount(four, 120, CHAR)).toBe(4);
  });

  it("reports no rows when no trace is named", () => {
    expect(legendRowCount([], 500, CHAR)).toBe(0);
    expect(legendRowCount(["  "], 500, CHAR)).toBe(0);
  });
});

describe("legendBottomMargin", () => {
  it("adds one row of height per legend row on top of the axis band", () => {
    expect(legendBottomMargin(0)).toBe(LEGEND_AXIS_BAND + LEGEND_BOTTOM_PAD);
    expect(legendBottomMargin(2)).toBe(LEGEND_AXIS_BAND + 2 * LEGEND_ROW_HEIGHT + LEGEND_BOTTOM_PAD);
  });
});

describe("withLegendRoom", () => {
  const roomy = (names: string[], width: number, height = 320, layout = darkLayout({})) =>
    withLegendRoom(layout, { width, height, names, charWidth: CHAR }) as Record<string, any>;

  it("anchors the legend to the figure bottom, not inside the plot margin", () => {
    const legend = roomy(TWO_LONG, 500).legend;
    expect(legend.x).toBe(0);
    expect(legend.xanchor).toBe("left");
    expect(legend.yref).toBe("container");
    expect(legend.yanchor).toBe("bottom");
    expect(legend.y).toBeCloseTo(LEGEND_BOTTOM_PAD / 320, 6);
  });

  it("leaves the whole axis band clear above a two-row legend", () => {
    const layout = roomy(TWO_LONG, 400);
    const rows = legendRowCount(TWO_LONG, 400 - layout.margin.l - layout.margin.r, CHAR);
    expect(rows).toBe(2);
    expect(layout.margin.b).toBeGreaterThanOrEqual(legendBottomMargin(rows));
    expect(layout.margin.b - rows * LEGEND_ROW_HEIGHT - LEGEND_BOTTOM_PAD).toBeGreaterThanOrEqual(LEGEND_AXIS_BAND);
  });

  it("grows the bottom margin when a narrower plot wraps the legend onto more rows", () => {
    const wide = roomy(TWO_LONG, 900).margin.b;
    const narrow = roomy(TWO_LONG, 380).margin.b;
    expect(narrow).toBeGreaterThan(wide);
  });

  it("keeps a bottom margin a page asked for when it is already larger", () => {
    const layout = roomy(["a"], 500, 320, darkLayout({ margin: { ...DARK_BASE.margin, b: 200 } }));
    expect(layout.margin.b).toBe(200);
  });

  it("leaves a chart with no legend untouched", () => {
    const base = darkLayout({});
    expect(withLegendRoom(base, { width: 500, height: 320, names: [], charWidth: CHAR })).toBe(base);
  });

  it("leaves a chart that turned its legend off untouched", () => {
    const base = darkLayout({ showlegend: false });
    expect(withLegendRoom(base, { width: 500, height: 320, names: TWO_LONG, charWidth: CHAR })).toBe(base);
  });
});
