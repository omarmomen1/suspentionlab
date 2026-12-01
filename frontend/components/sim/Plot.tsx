"use client";

import dynamic from "next/dynamic";
import React from "react";
import { type PlotParams } from "react-plotly.js";

const loading = () => (
  <div className="w-full h-full min-h-[180px] flex flex-col items-center justify-center bg-[#0d0d0f]/40 border border-white/[0.03] rounded-lg animate-pulse">
    <div className="flex items-center gap-2 text-xs font-mono tracking-widest text-zinc-300">
      <div className="w-1.5 h-1.5 rounded-full bg-signal/40 animate-ping" />
      INITIALIZING GRAPH
    </div>
  </div>
);

// The plotly.js name is an npm alias to the Cartesian distribution. This also
// satisfies react-plotly's peer dependency without reinstalling the full source
// package (and its unused MapLibre tree). No geo bundle is imported.
const CartesianPlot = dynamic(async () => {
  const [{ default: create }, { default: Plotly }] = await Promise.all([
    import("react-plotly.js/factory"), import("plotly.js"),
  ]);
  return create(Plotly);
}, { ssr: false, loading });

const Gl3dPlot = dynamic(async () => {
  const [{ default: create }, { default: Plotly }] = await Promise.all([
    import("react-plotly.js/factory"), import("plotly.js-gl3d-dist-min"),
  ]);
  return create(Plotly);
}, { ssr: false, loading });

const FinancePlot = dynamic(async () => {
  const [{ default: create }, { default: Plotly }] = await Promise.all([
    import("react-plotly.js/factory"), import("plotly.js-finance-dist-min"),
  ]);
  return create(Plotly);
}, { ssr: false, loading });

const DEFAULT_CONFIG: Partial<PlotParams["config"]> = {
  displaylogo: false,
  responsive: true,
  displayModeBar: true,
  modeBarButtonsToRemove: ["lasso2d", "select2d", "autoScale2d"],
};

export default function Plot(props: PlotParams) {
  const { config, ...rest } = props;
  const types = props.data.map((trace) => trace.type || "scatter");
  // Current 3D plots mix surface/scatter3d with scatter. The waterfall uses the
  // finance bundle. All other current traces are in the Cartesian bundle.
  const Component = types.some((type) => ["surface", "scatter3d", "mesh3d", "cone", "volume", "isosurface", "streamtube"].includes(type))
    ? Gl3dPlot : types.includes("waterfall") ? FinancePlot : CartesianPlot;
  return <Component config={{ ...DEFAULT_CONFIG, ...(config as object) }} {...rest} />;
}
