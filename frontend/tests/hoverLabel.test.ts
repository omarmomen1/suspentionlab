import { describe, expect, it } from "vitest";

import { DARK_BASE, darkLayout, hoverLabel } from "../components/sim/theme";

// Plotly cuts a trace name to 15 characters inside the hover box unless namelength says
// otherwise, which is why "Total Steer Angle δ" read as "Total Steer Ang..." in the
// tooltip the app draws itself. These pin that the shared config asks for the whole name.

describe("hoverLabel", () => {
  it("asks for the whole trace name, not Plotly's 15-character cut", () => {
    expect(hoverLabel().namelength).toBe(-1);
  });

  it("keeps the colours the caller passes", () => {
    const label = hoverLabel({ bgcolor: "#0d0d0f", bordercolor: "#333", font: { color: "#ccc" } });
    expect(label.bgcolor).toBe("#0d0d0f");
    expect(label.bordercolor).toBe("#333");
    expect(label.font.color).toBe("#ccc");
    expect(label.namelength).toBe(-1);
  });

  it("lets a page with very long series names cap the box instead", () => {
    expect(hoverLabel({}, 40).namelength).toBe(40);
  });

  it("carries the setting into every layout the theme builds", () => {
    expect(DARK_BASE.hoverlabel.namelength).toBe(-1);
    expect((darkLayout({}) as { hoverlabel?: { namelength?: number } }).hoverlabel?.namelength).toBe(-1);
  });
});
