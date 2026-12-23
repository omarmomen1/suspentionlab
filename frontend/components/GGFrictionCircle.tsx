


"use client";

import Plot from "./sim/Plot";

interface GGFrictionCircleProps {
  /** Peak resultant G in the dataset, or null when it has no lateral/longitudinal channel. */
  maxG: number | null;
  latG: number | null;
  longG: number | null;
  /** Wave 5A: full sampled (lat, long) G point cloud from real telemetry. */
  points?: { latG: number[]; longG: number[] };
}

export default function GGFrictionCircle({ maxG, latG, longG, points }: GGFrictionCircleProps) {
  // A dataset with no G channel has no envelope to draw. Say so instead of drawing a
  // circle at a default radius, which would read as the tyre limit of this run.
  if (maxG === null) {
    return (
      <div
        role="region"
        aria-label="G-G Friction Circle"
        className="w-full h-full flex items-center justify-center bg-surface-sunken rounded-xl border border-white/10 p-4 text-center"
      >
        <span className="text-xs font-mono text-neutral-400">
          G-G friction circle: not available - this dataset has no lateral or longitudinal G channel.
        </span>
      </div>
    );
  }
  const lat = latG ?? 0;
  const long = longG ?? 0;
  const currentTotalG = Math.sqrt(lat * lat + long * long);
  const exploitationPct = maxG > 0 ? ((currentTotalG / maxG) * 100).toFixed(0) : "0";
  const axisBound = Math.max(3, Math.ceil(Math.max(maxG, Math.abs(lat), Math.abs(long)) * 1.15 * 10) / 10);

  // We use Plotly shapes to draw the theoretical max G circle
  const circleShape: any = {
    type: "circle" as const,
    x0: -maxG,
    y0: -maxG,
    x1: maxG,
    y1: maxG,
    line: { color: "rgba(200,240,75, 0.5)", width: 2, dash: "dot" },
    fillcolor: "rgba(200,240,75, 0.05)"
  };

  return (
    <div
      role="region"
      aria-label="G-G Friction Circle"
      className="w-full h-full flex flex-col items-center justify-center bg-surface-sunken rounded-xl border border-white/10 p-2 relative"
    >
      <span className="sr-only">
        G-G Friction Circle: Current Lateral acceleration is {lat.toFixed(2)} g, Longitudinal acceleration is {long.toFixed(2)} g. Resultant acceleration {currentTotalG.toFixed(2)} g ({exploitationPct}% of {maxG.toFixed(2)} g tire limit).
      </span>
      <Plot
        data={[
          ...(points && points.latG.length > 0
            ? [{
                x: points.latG,
                y: points.longG,
                type: "scatter" as const,
                mode: "markers" as const,
                marker: { color: "rgba(200,240,75, 0.35)", size: 3, symbol: "circle" },
                name: "Sampled G-G points",
                hoverinfo: "skip" as const,
              }]
            : []),
          {
            x: [lat],
            y: [long],
            type: "scatter",
            mode: "markers",
            marker: { color: "#C8F04B", size: 12, symbol: "circle" },
            name: "Actual G"
          }
        ]}
        layout={{
          title: { text: "G-G Friction Circle", font: { color: "#ffffff", size: 14 } },
          paper_bgcolor: "transparent",
          plot_bgcolor: "transparent",
          xaxis: { 
            title: { text: "Lat G (+ left)", font: { color: "#9ca3af" } },
            range: [-axisBound, axisBound], 
            gridcolor: "rgba(255,255,255,0.1)", 
            zerolinecolor: "rgba(255,255,255,0.3)",
            tickfont: { color: "#9ca3af" }
          },
          yaxis: { 
            title: { text: "Long G (+ forward)", font: { color: "#9ca3af" } },
            range: [-axisBound, axisBound], 
            gridcolor: "rgba(255,255,255,0.1)", 
            zerolinecolor: "rgba(255,255,255,0.3)",
            tickfont: { color: "#9ca3af" }
          },
          shapes: [circleShape],
          showlegend: false,
          margin: { l: 50, r: 40, t: 40, b: 50 },
          width: 300,
          height: 300
        }}
        config={{ displayModeBar: false }}
      />
    </div>
  );
}

