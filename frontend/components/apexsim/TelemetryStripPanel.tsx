"use client";

import React, { useMemo } from "react";
import EmptyState from "../v2/EmptyState";
import type { SimulateResponse } from "../../lib/apexsimClient";

export interface TelemetryStripPanelProps {
  simResult: SimulateResponse | null;
  activeNodeIndex: number;
  onSelectNodeIndex: (index: number) => void;
}

interface StripDef {
  id: string;
  label: string;
  unit: string;
  minVal: number;
  maxVal: number;
  series: Array<{ color: string; name: string; values: number[] }>;
  refLine?: { value: number; color: string; label: string };
}

export default function TelemetryStripPanel({
  simResult,
  activeNodeIndex,
  onSelectNodeIndex,
}: TelemetryStripPanelProps) {
  const strips = useMemo((): StripDef[] | null => {
    const nodes = simResult?.run.nodes;
    if (!nodes || nodes.speed_ms.length < 2) return null;
    const n = nodes.speed_ms.length;
    const speedKph = nodes.speed_ms.map((v) => v * 3.6);
    const kvArr = simResult?.track.kappa_vert ?? [];
    const azG = nodes.speed_ms.map((v, i) => (9.80665 + v * v * (kvArr[i] ?? 0)) / 9.80665);

    const frontRhMm: number[] = [];
    const rearRhMm: number[] = [];
    for (let i = 0; i < n; i++) {
      const f = Math.min(nodes.ride_heights_m.FL?.[i] ?? 0, nodes.ride_heights_m.FR?.[i] ?? 0) * 1000;
      const r = Math.min(nodes.ride_heights_m.RL?.[i] ?? 0, nodes.ride_heights_m.RR?.[i] ?? 0) * 1000;
      frontRhMm.push(f);
      rearRhMm.push(r);
    }

    const maxKph = Math.max(60, ...speedKph);
    const maxG = Math.max(2.0, ...nodes.lat_g.map(Math.abs), ...nodes.long_g.map(Math.abs));
    const maxRh = Math.max(45, ...frontRhMm, ...rearRhMm);
    const minAz = Math.min(0.5, ...azG);
    const maxAz = Math.max(1.8, ...azG);

    return [
      {
        id: "speed",
        label: "Speed",
        unit: "km/h",
        minVal: 0,
        maxVal: maxKph,
        series: [{ color: "#C8F04B", name: "Speed", values: speedKph }],
      },
      {
        id: "accel",
        label: "Lateral & Longitudinal Accel",
        unit: "g",
        minVal: -maxG,
        maxVal: maxG,
        series: [
          { color: "#57C8DC", name: "Lat G", values: nodes.lat_g },
          { color: "#FFB84D", name: "Long G", values: nodes.long_g },
        ],
        refLine: { value: 0, color: "#374151", label: "0 g" },
      },
      {
        id: "ride-height",
        label: "Front & Rear Min Clearance",
        unit: "mm",
        minVal: 0,
        maxVal: maxRh,
        series: [
          { color: "#4AD991", name: "Front", values: frontRhMm },
          { color: "#57C8DC", name: "Rear", values: rearRhMm },
        ],
        refLine: { value: 10, color: "#FF5C5C", label: "10 mm plank floor" },
      },
      {
        id: "az-eff",
        label: "Effective Vertical Load Factor (a_z,eff / g)",
        unit: "g",
        minVal: minAz,
        maxVal: maxAz,
        series: [{ color: "#C8F04B", name: "a_z,eff", values: azG }],
        refLine: { value: 1.0, color: "#4B5563", label: "1.0 g" },
      },
    ];
  }, [simResult]);

  if (!simResult || !strips) {
    return (
      <section className="rounded border border-hairline bg-panel p-4">
        <div className="flex items-center justify-between">
          <h2 className="font-[var(--font-display)] text-base font-bold text-white">
            Synchronized Distance Telemetry Strip
          </h2>
          <EmptyState kind="not_run" />
        </div>
      </section>
    );
  }

  const n = simResult.run.nodes.speed_ms.length;
  const clampedIdx = Math.min(activeNodeIndex, n - 1);
  const cursorX = n > 1 ? (clampedIdx / (n - 1)) * 720 : 0;

  const handleSvgClick = (e: React.MouseEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    if (rect.width <= 0) return;
    const frac = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    onSelectNodeIndex(Math.round(frac * (n - 1)));
  };

  return (
    <section
      data-testid="telemetry-strip-panel"
      className="space-y-3 rounded border border-hairline bg-panel p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-[var(--font-display)] text-base font-bold text-white">
          Synchronized Distance Telemetry Channels
        </h2>
        <span className="text-xs font-mono tabular-nums text-gray-400">
          Lap Distance: 0 → {simResult.run.track_length_m.toFixed(1)} m (click chart to scrub)
        </span>
      </div>

      <div className="space-y-2.5">
        {strips.map((strip) => {
          const h = 76;
          const span = Math.max(1e-6, strip.maxVal - strip.minVal);
          const toY = (v: number) => h - 6 - ((v - strip.minVal) / span) * (h - 12);
          return (
            <div key={strip.id} className="rounded border border-hairline bg-carbon p-2.5">
              <div className="mb-1 flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-semibold text-gray-200">{strip.label}</span>
                <div className="flex items-center gap-3 font-mono tabular-nums">
                  {strip.series.map((s) => (
                    <span key={s.name} style={{ color: s.color }}>
                      {s.name}: {s.values[clampedIdx]?.toFixed(2)} {strip.unit}
                    </span>
                  ))}
                </div>
              </div>

              <svg
                viewBox={`0 0 720 ${h}`}
                onClick={handleSvgClick}
                className="h-20 w-full cursor-ew-resize rounded border border-hairline bg-panel"
              >
                {strip.refLine && (
                  <line
                    x1="0"
                    y1={toY(strip.refLine.value)}
                    x2="720"
                    y2={toY(strip.refLine.value)}
                    stroke={strip.refLine.color}
                    strokeWidth="1"
                    strokeDasharray="4 4"
                  />
                )}
                {strip.series.map((s) => {
                  const d = s.values
                    .map((v, i) => {
                      const x = (i / (s.values.length - 1)) * 720;
                      return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${toY(v).toFixed(1)}`;
                    })
                    .join(" ");
                  return <path key={s.name} d={d} fill="none" stroke={s.color} strokeWidth="1.75" />;
                })}
                <line x1={cursorX} y1="0" x2={cursorX} y2={h} stroke="#FFFFFF" strokeWidth="1.5" />
              </svg>
            </div>
          );
        })}
      </div>
    </section>
  );
}
