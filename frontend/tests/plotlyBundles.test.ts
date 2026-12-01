import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";

describe("non-geo Plotly distributions", () => {
  it("keeps the peer dependency aliased without installing the full geo tree", () => {
    const pkg = JSON.parse(fs.readFileSync(path.resolve("package.json"), "utf8"));
    expect(pkg.dependencies["plotly.js"]).toBe("npm:plotly.js-cartesian-dist-min@3.6.0");
    const lock = JSON.parse(fs.readFileSync(path.resolve("package-lock.json"), "utf8"));
    expect(Object.keys(lock.packages).some((key) => /node_modules\/(maplibre-gl|mapbox-gl)$/.test(key))).toBe(false);
  });

  it("preserves 3D and waterfall routing instead of silently downgrading them", () => {
    const source = fs.readFileSync(path.resolve("components/sim/Plot.tsx"), "utf8");
    expect(source).toContain('import("react-plotly.js/factory")');
    expect(source).toContain('import("plotly.js-gl3d-dist-min")');
    expect(source).toContain('import("plotly.js-finance-dist-min")');
    expect(source).not.toContain('import("react-plotly.js")');
  });
});
