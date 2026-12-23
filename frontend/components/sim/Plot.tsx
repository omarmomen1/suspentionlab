"use client";

import dynamic from "next/dynamic";
import React from "react";
import { type PlotParams } from "react-plotly.js";
import { MONO_FAMILY, withLegendRoom } from "./theme";

const loading = () => (
  <div className="w-full h-full min-h-[180px] flex flex-col items-center justify-center bg-surface-sunken/40 border border-white/[0.03] rounded-lg animate-pulse">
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

// The theme font is monospace, so one measured character gives the width of any
// legend label. Measured once in the browser against the same 11px font Plotly
// uses for legend entries.
let legendCharWidth: number | null = null;
function measureLegendCharWidth(): number {
  if (legendCharWidth != null) return legendCharWidth;
  const ctx = document.createElement("canvas").getContext("2d");
  if (!ctx) {
    legendCharWidth = 6.6;
    return legendCharWidth;
  }
  ctx.font = `11px ${MONO_FAMILY}`;
  legendCharWidth = ctx.measureText("MMMMMMMMMMMMMMMMMMMM").width / 20;
  return legendCharWidth;
}

function legendNames(data: PlotParams["data"]): string[] {
  return data
    .filter((trace) => (trace as { showlegend?: boolean }).showlegend !== false)
    .map((trace) => (typeof (trace as { name?: unknown }).name === "string" ? ((trace as { name: string }).name) : ""))
    .filter((name) => name.trim().length > 0);
}

export default function Plot(props: PlotParams) {
  const { config, ...rest } = props;
  // Plotly's own node carries the rendered size; measure it there and re-derive
  // the legend room on every resize, so no page has to reserve space by hand.
  const plotNode = React.useRef<HTMLElement | null>(null);
  const [box, setBox] = React.useState<{ width: number; height: number } | null>(null);
  const measure = React.useCallback(() => {
    const node = plotNode.current;
    if (!node) return;
    const width = node.clientWidth;
    const height = node.clientHeight;
    setBox((prev) => (prev && prev.width === width && prev.height === height ? prev : { width, height }));
  }, []);
  const onInitialized = React.useCallback((_figure: unknown, graphDiv: HTMLElement) => {
    plotNode.current = graphDiv;
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => measure());
    observer.observe(graphDiv);
  }, [measure]);
  const layout = React.useMemo<PlotParams["layout"]>(() => {
    if (!box) return (rest.layout ?? {}) as PlotParams["layout"];
    return (withLegendRoom(rest.layout, {
      width: box.width,
      height: box.height,
      names: legendNames(props.data),
      charWidth: measureLegendCharWidth(),
    }) ?? {}) as PlotParams["layout"];
  }, [rest.layout, props.data, box]);
  const types = props.data.map((trace) => trace.type || "scatter");
  // Current 3D plots mix surface/scatter3d with scatter. The waterfall uses the
  // finance bundle. All other current traces are in the Cartesian bundle.
  const Component = types.some((type) => ["surface", "scatter3d", "mesh3d", "cone", "volume", "isosurface", "streamtube"].includes(type))
    ? Gl3dPlot : types.includes("waterfall") ? FinancePlot : CartesianPlot;
  return <Component config={{ ...DEFAULT_CONFIG, ...(config as object) }} {...rest} layout={layout} onInitialized={onInitialized} />;
}
