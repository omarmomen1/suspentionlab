"use client";

import React, { useMemo, useState } from "react";
import { Activity, Layers, Maximize2 } from "lucide-react";
import SampleDemoTelemetryBadge from "./SampleDemoTelemetryBadge";

interface TelemetryChartProps {
  title?: string;
  channelName?: string;
  unit?: string;
  timestamps?: number[];
  measured?: number[];
  simulated?: number[];
  showResiduals?: boolean;
  className?: string;
}

export default function TelemetryChart({
  title = "Suspension Travel & Damper Dynamics",
  channelName = "Damper Disp RL",
  unit = "mm",
  timestamps,
  measured,
  simulated,
  showResiduals = true,
  className = "",
}: TelemetryChartProps) {
  const [hoverIndex, setHoverIndex] = useState<number | null>(null);

  const isUsingDemoTrace = !(timestamps && timestamps.length > 0 && (measured || simulated));

  // Generate realistic deterministic physics traces if props are not supplied
  const data = useMemo(() => {
    if (!isUsingDemoTrace && timestamps) {
      return {
        t: timestamps,
        m: measured || [],
        s: simulated || [],
      };
    }

    // No run behind this chart: nothing is generated.
    return { t: [] as number[], m: [] as number[], s: [] as number[] };
  }, [isUsingDemoTrace, timestamps, measured, simulated]);

  if (isUsingDemoTrace) {
    return (
      <div data-testid="telemetry-chart-empty" className={`p-5 rounded-3xl bg-[#0e0e13] border border-white/[0.08] ${className}`}>
        <div className="text-xs font-mono text-signal uppercase tracking-wider font-bold flex items-center gap-1.5">
          <Activity size={12} /> High-Resolution Trace Overlay
        </div>
        <h4 className="text-sm font-bold text-white tracking-tight mt-0.5">{title}</h4>
        <p className="mt-4 text-sm text-zinc-400">
          No telemetry loaded for {channelName}. Import a session and run the correlation to see measured and simulated traces here.
        </p>
      </div>
    );
  }

  // Compute bounding box
  const minVal = Math.min(...data.m, ...data.s, 0);
  const maxVal = Math.max(...data.m, ...data.s, 35);
  const valRange = maxVal - minVal || 1;

  const svgWidth = 700;
  const svgHeight = 220;
  const padLeft = 45;
  const padRight = 20;
  const padTop = 20;
  const padBottom = 35;
  const plotWidth = svgWidth - padLeft - padRight;
  const plotHeight = svgHeight - padTop - padBottom;

  const toX = (index: number) => padLeft + (index / (data.t.length - 1)) * plotWidth;
  const toY = (val: number) => padTop + plotHeight - ((val - minVal) / valRange) * plotHeight;

  // Build SVG path strings
  const measuredPath = data.m
    .map((v, i) => `${i === 0 ? "M" : "L"} ${toX(i).toFixed(1)} ${toY(v).toFixed(1)}`)
    .join(" ");

  const simulatedPath = data.s
    .map((v, i) => `${i === 0 ? "M" : "L"} ${toX(i).toFixed(1)} ${toY(v).toFixed(1)}`)
    .join(" ");

  // Residual polygon
  const residualArea = `${measuredPath} L ${toX(data.s.length - 1)} ${toY(
    data.s[data.s.length - 1]
  )} ` + data.s
    .map((v, i) => `L ${toX(data.s.length - 1 - i).toFixed(1)} ${toY(data.s[data.s.length - 1 - i]).toFixed(1)}`)
    .join(" ") + " Z";

  // Footer values come from the supplied traces only. A demo trace has no run behind it.
  let residualLabel = "Peak residual: not available (no measured vs simulated run)";
  let samplingLabel = "Sampling rate: not available";
  if (!isUsingDemoTrace && data.m.length > 0 && data.m.length === data.s.length) {
    let peak = 0;
    let at = 0;
    data.m.forEach((v, i) => {
      const r = v - data.s[i];
      if (Math.abs(r) > Math.abs(peak)) {
        peak = r;
        at = data.t[i];
      }
    });
    residualLabel = `Peak residual: ${peak >= 0 ? "+" : ""}${peak.toFixed(2)} ${unit} @ T = ${at.toFixed(2)}s`;
  }
  if (!isUsingDemoTrace && data.t.length > 1) {
    const dts = data.t.slice(1).map((v, i) => v - data.t[i]).sort((a, b) => a - b);
    const dt = dts[Math.floor(dts.length / 2)];
    if (dt > 0) samplingLabel = `Sampling rate: ${(1 / dt).toFixed(0)} Hz (median step)`;
  }

  return (
    <div className={`p-5 rounded-3xl bg-[#0e0e13] border border-white/[0.08] shadow-2xl flex flex-col justify-between ${className}`}>
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="text-xs font-mono text-signal uppercase tracking-wider font-bold flex items-center gap-1.5">
              <Activity size={12} /> High-Resolution Trace Overlay
            </div>
            {isUsingDemoTrace && <SampleDemoTelemetryBadge size="xs" />}
          </div>
          <h4 className="text-sm font-bold text-white tracking-tight mt-0.5">{title}</h4>
        </div>

        {/* Legend */}
        <div className="flex items-center gap-4 text-xs font-mono">
          {/* The legend names the series the chart drew. A caller can supply simulated traces with no
              measured ones, and "MEASURED" would then sit beside a line that is not on the chart. */}
          {data.m.length > 0 && (
            <div className="flex items-center gap-1.5 text-zinc-200">
              <span className="w-2.5 h-1 bg-zinc-200 rounded-full" />
              <span>MEASURED</span>
            </div>
          )}
          <div className="flex items-center gap-1.5 text-signal">
            <span className="w-2.5 h-1 bg-signal rounded-full" />
            <span>SIMULATED (RK45)</span>
          </div>
          {showResiduals && (
            <div className="flex items-center gap-1.5 text-signal">
              <span className="w-2 h-2 bg-black/30 border border-signal/40 rounded-sm" />
              <span>RESIDUAL DIVERGENCE</span>
            </div>
          )}
        </div>
      </div>

      {/* SVG Canvas */}
      <div className="relative w-full overflow-hidden select-none">
        <svg
          viewBox={`0 0 ${svgWidth} ${svgHeight}`}
          className="w-full h-auto"
          onMouseMove={(e) => {
            const rect = e.currentTarget.getBoundingClientRect();
            const relX = ((e.clientX - rect.left) / rect.width) * svgWidth;
            const idx = Math.round(((relX - padLeft) / plotWidth) * (data.t.length - 1));
            if (idx >= 0 && idx < data.t.length) setHoverIndex(idx);
          }}
          onMouseLeave={() => setHoverIndex(null)}
        >
          {/* Sector Overlay Bands */}
          <rect
            x={padLeft}
            y={padTop}
            width={plotWidth * 0.3}
            height={plotHeight}
            fill="#3b82f6"
            fillOpacity="0.04"
          />
          <text x={padLeft + 10} y={padTop + 14} fill="#60a5fa" fontSize="9" fontFamily="monospace">
            STRAIGHT BRAKING
          </text>

          <rect
            x={padLeft + plotWidth * 0.3}
            y={padTop}
            width={plotWidth * 0.4}
            height={plotHeight}
            fill="#C8F04B"
            fillOpacity="0.05"
          />
          <text
            x={padLeft + plotWidth * 0.3 + 10}
            y={padTop + 14}
            fill="#C8F04B"
            fontSize="9"
            fontFamily="monospace"
          >
            TRAIL-BRAKE ENTRY (T9-11)
          </text>

          <rect
            x={padLeft + plotWidth * 0.7}
            y={padTop}
            width={plotWidth * 0.3}
            height={plotHeight}
            fill="#C8F04B"
            fillOpacity="0.04"
          />
          <text
            x={padLeft + plotWidth * 0.7 + 10}
            y={padTop + 14}
            fill="#C8F04B"
            fontSize="9"
            fontFamily="monospace"
          >
            MID-CORNER APEX
          </text>

          {/* Grid lines */}
          {[0, 0.25, 0.5, 0.75, 1].map((pct, i) => {
            const y = padTop + plotHeight * pct;
            const val = maxVal - pct * valRange;
            return (
              <g key={i}>
                <line
                  x1={padLeft}
                  y1={y}
                  x2={padLeft + plotWidth}
                  y2={y}
                  stroke="#ffffff"
                  strokeOpacity="0.06"
                  strokeDasharray="3 3"
                />
                <text
                  x={padLeft - 8}
                  y={y + 3}
                  fill="#71717a"
                  fontSize="9"
                  fontFamily="monospace"
                  textAnchor="end"
                >
                  {val.toFixed(0)}
                </text>
              </g>
            );
          })}

          {/* Residual Shaded Area */}
          {showResiduals && (
            <path d={residualArea} fill="#C8F04B" fillOpacity="0.12" stroke="none" />
          )}

          {/* Simulated Trace */}
          <path
            d={simulatedPath}
            fill="none"
            stroke="#C8F04B"
            strokeWidth="2"
            strokeLinecap="round"
          />

          {/* Measured Trace */}
          <path
            d={measuredPath}
            fill="none"
            stroke="#e5e7eb"
            strokeWidth="1.8"
            strokeLinecap="round"
          />

          {/* Interactive Crosshair Cursor */}
          {hoverIndex !== null && (
            <g>
              <line
                x1={toX(hoverIndex)}
                y1={padTop}
                x2={toX(hoverIndex)}
                y2={padTop + plotHeight}
                stroke="#ffffff"
                strokeWidth="1"
                strokeDasharray="2 2"
              />
              <circle
                cx={toX(hoverIndex)}
                cy={toY(data.m[hoverIndex])}
                r="3.5"
                fill="#e5e7eb"
              />
              <circle
                cx={toX(hoverIndex)}
                cy={toY(data.s[hoverIndex])}
                r="3.5"
                fill="#C8F04B"
              />
            </g>
          )}
        </svg>

        {/* Hover Inspector Readout */}
        {hoverIndex !== null && (
          <div className="absolute top-2 right-2 p-2 rounded-xl bg-black/90 border border-white/20 font-mono text-xs shadow-xl space-y-0.5 pointer-events-none">
            <div className="text-gray-400">Time: {data.t[hoverIndex].toFixed(2)} s</div>
            <div className="text-signal font-bold">
              Measured: {data.m[hoverIndex]} {unit}
            </div>
            <div className="text-signal font-bold">
              Simulated: {data.s[hoverIndex]} {unit}
            </div>
            <div className="text-signal font-bold">
              Residual: {(data.m[hoverIndex] - data.s[hoverIndex]).toFixed(2)} {unit}
            </div>
          </div>
        )}
      </div>

      {/* Footer / Operating Band Callout */}
      <div className="mt-3 pt-2.5 border-t border-white/[0.06] flex items-center justify-between text-xs font-mono text-zinc-400">
        <span>Channel: {channelName} ({unit})</span>
        <span>{samplingLabel}</span>
        <span className="text-signal">{residualLabel}</span>
      </div>
    </div>
  );
}
