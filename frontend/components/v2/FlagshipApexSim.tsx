"use client";

/**
 * FlagshipApexSim — the ApexSim 2.0 panel on the landing page.
 *
 * The chart is not an illustration. It is one solve of the published GT3 preset on the
 * published Silverstone GP track, exported by scripts/apexsim/export_landing_run.py and
 * committed as lib/apexsimLandingRun.json with the solver's own record attached: passes used,
 * convergence, start/finish closure, peak lateral g, confidence tier and the input-manifest
 * hash. Re-run the exporter on a new build and the file changes.
 *
 * What the chart shows that a marketing trace would not: every node is coloured by what the
 * solver says was limiting the car there (cornering limit, power, braking), so the shape of the
 * lap is an argument rather than a decoration.
 *
 * The axes are drawn in DOM rather than inside the SVG: the SVG stretches to its box with
 * preserveAspectRatio="none" so the same drawing fills a 1440px column and a 390px phone without
 * letterboxing, and stretched SVG text would go with it. Strokes carry vector-effect so their
 * width survives the stretch.
 */

import React, { useMemo } from "react";
import Link from "next/link";
import run from "../../lib/apexsimLandingRun.json";

interface RunFile {
  git_sha: string;
  vehicle_label: string;
  track_label: string;
  lap_time_s: number;
  track_length_m: number;
  passes_used: number;
  solver_converged: boolean;
  lap_completed: boolean;
  seam_gap_pct: number;
  confidence_tier: string;
  run_hash: string;
  peak_lat_g: number;
  peak_long_g: number;
  sector_times_s: number[];
  assumed_input_count: number;
  measured_input_count: number;
  nodes: { s_m: number[]; speed_kph: number[]; lat_g: number[]; regime: string[] };
}

const RUN = run as RunFile;

const SIGNAL = "#C8F04B";
const MEASURED = "#57C8DC";
const NEUTRAL = "#9CA3AF";

const REGIME_COLOR: Record<string, string> = {
  CORNER_UNDERSTEER: SIGNAL,
  CORNER_OVERSTEER: SIGNAL,
  POWER: MEASURED,
  BRAKING: NEUTRAL,
};

const W = 1000;
const SPEED_TOP = 4;
const SPEED_BOTTOM = 246;
const LAT_TOP = 264;
const LAT_BOTTOM = 334;
const H = 340;
const SPEED_MAX = 300;
const LAT_MAX = 2.5;

const fmtLap = (s: number) => {
  const m = Math.floor(s / 60);
  const rest = s - m * 60;
  return `${m}:${rest.toFixed(3).padStart(6, "0")}`;
};

export default function FlagshipApexSim() {
  const { speedSegments, latPath, latArea, speedTicks, distanceTicks } = useMemo(() => {
    const { s_m: s, speed_kph: v, lat_g: lat, regime } = RUN.nodes;
    const x = (dist: number) => (dist / RUN.track_length_m) * W;
    const y = (kph: number) => SPEED_BOTTOM - (kph / SPEED_MAX) * (SPEED_BOTTOM - SPEED_TOP);
    const yLat = (g: number) => LAT_BOTTOM - (Math.min(g, LAT_MAX) / LAT_MAX) * (LAT_BOTTOM - LAT_TOP);

    const segments: { d: string; color: string }[] = [];
    for (let i = 0; i < s.length - 1; i += 1) {
      segments.push({
        d: `M ${x(s[i]).toFixed(1)} ${y(v[i]).toFixed(1)} L ${x(s[i + 1]).toFixed(1)} ${y(v[i + 1]).toFixed(1)}`,
        color: REGIME_COLOR[regime[i]] ?? SIGNAL,
      });
    }

    const pts = s.map((d, i) => `${x(d).toFixed(1)} ${yLat(lat[i]).toFixed(1)}`);
    const line = `M ${pts.join(" L ")}`;
    const area = `${line} L ${x(s[s.length - 1]).toFixed(1)} ${LAT_BOTTOM} L ${x(s[0]).toFixed(1)} ${LAT_BOTTOM} Z`;

    const sTicks = [0, 100, 200, 300].map((kph) => ({ kph, top: (y(kph) / H) * 100 }));
    const dTicks: { label: string; left: number }[] = [];
    for (let d = 0; d <= RUN.track_length_m; d += 1000) {
      dTicks.push({ label: d === 0 ? "0" : `${d / 1000} km`, left: (d / RUN.track_length_m) * 100 });
    }

    return { speedSegments: segments, latPath: line, latArea: area, speedTicks: sTicks, distanceTicks: dTicks };
  }, []);

  const counts = RUN.nodes.regime.reduce<Record<string, number>>((acc, r) => {
    acc[r] = (acc[r] ?? 0) + 1;
    return acc;
  }, {});
  const total = RUN.nodes.regime.length;
  const cornerShare = ((counts.CORNER_UNDERSTEER ?? 0) + (counts.CORNER_OVERSTEER ?? 0)) / total;
  const powerShare = (counts.POWER ?? 0) / total;
  const brakingShare = (counts.BRAKING ?? 0) / total;

  return (
    <article
      data-testid="flagship-apexsim"
      className="flex h-full flex-col rounded border border-hairline bg-panel"
    >
      <header className="flex flex-wrap items-start justify-between gap-3 border-b border-hairline p-5">
        <div>
          <div className="flex items-center gap-2">
            <span
              data-testid="apexsim-state"
              className="inline-flex items-center gap-1.5 rounded border border-signal/60 bg-black/30 px-2 py-0.5 text-xs font-bold uppercase tracking-[0.14em] text-signal"
            >
              <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-current" />
              Ships today
            </span>
            <span className="text-xs uppercase tracking-[0.14em] text-gray-500">Flagship 01</span>
          </div>
          <h3 className="mt-2 font-[var(--font-display)] text-2xl font-bold text-white">ApexSim 2.0</h3>
          <p className="mt-1 max-w-xl text-sm leading-relaxed text-gray-400">
            The lap simulator. A quasi-steady solver over a 3D elevation track with Pacejka
            <code className="mx-1 rounded border border-hairline bg-carbon px-1 py-0.5 font-mono text-xs">.tir</code>
            tyres, per-corner loads, and a why-chain that names what limited the car at every node.
          </p>
        </div>
        <Link
          href="/apexsim"
          className="rounded border border-signal bg-signal px-4 py-2 text-xs font-bold text-carbon transition-colors hover:brightness-110"
        >
          Open ApexSim 2.0 Studio
        </Link>
      </header>

      <div className="flex flex-1 flex-col p-5">
        <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
          <div>
            <p className="text-xs uppercase tracking-[0.16em] text-gray-500">
              {RUN.vehicle_label} · {RUN.track_label} · {RUN.track_length_m.toFixed(0)} m
            </p>
            <p className="mt-1 flex items-baseline gap-3">
              <span data-testid="apexsim-lap" className="v2-num text-3xl font-bold text-white">
                {fmtLap(RUN.lap_time_s)}
              </span>
              <span className="text-xs text-gray-400">solver lap time</span>
            </p>
          </div>
          <ul className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-gray-400">
            <li>
              <span className="v2-num text-gray-200">{RUN.peak_lat_g.toFixed(2)} g</span> peak lateral
            </li>
            <li>
              <span className="v2-num text-gray-200">{RUN.peak_long_g.toFixed(2)} g</span> peak longitudinal
            </li>
            <li>
              <span className="v2-num text-gray-200">{RUN.passes_used}</span> passes
            </li>
            <li>
              <span className="v2-num text-gray-200">{RUN.seam_gap_pct.toFixed(2)}%</span> start/finish gap
            </li>
          </ul>
        </div>

        {/* Chart: axes in DOM, geometry in a stretched SVG */}
        <div className="mt-4">
          <div className="flex gap-2">
            <div className="relative w-6 shrink-0" aria-hidden>
              {speedTicks.map((t) => (
                <span
                  key={t.kph}
                  className="v2-num absolute right-0 -translate-y-1/2 text-xs text-gray-500"
                  style={{ top: `${t.top}%` }}
                >
                  {t.kph}
                </span>
              ))}
            </div>
            <div className="min-w-0 flex-1">
              <svg
                data-testid="apexsim-trace"
                viewBox={`0 0 ${W} ${H}`}
                preserveAspectRatio="none"
                className="h-[190px] w-full sm:h-[250px]"
                role="img"
                aria-label={`Speed trace for one ApexSim run of ${RUN.vehicle_label} at ${RUN.track_label}, coloured by what limited the car at each node, with lateral acceleration underneath.`}
              >
                {speedTicks.map((t) => {
                  const yPos = (t.top / 100) * H;
                  return (
                    <line
                      key={t.kph}
                      x1={0}
                      x2={W}
                      y1={yPos}
                      y2={yPos}
                      stroke="rgba(255,255,255,0.10)"
                      strokeWidth={1}
                      vectorEffect="non-scaling-stroke"
                    />
                  );
                })}
                {distanceTicks.map((t) => (
                  <line
                    key={t.label}
                    x1={(t.left / 100) * W}
                    x2={(t.left / 100) * W}
                    y1={SPEED_TOP}
                    y2={LAT_BOTTOM}
                    stroke="rgba(255,255,255,0.06)"
                    strokeWidth={1}
                    vectorEffect="non-scaling-stroke"
                  />
                ))}

                {speedSegments.map((seg, i) => (
                  <path
                    key={i}
                    d={seg.d}
                    stroke={seg.color}
                    strokeWidth={2}
                    fill="none"
                    strokeLinecap="round"
                    vectorEffect="non-scaling-stroke"
                  />
                ))}

                <path d={latArea} fill="rgba(87,200,220,0.12)" stroke="none" />
                <path
                  d={latPath}
                  stroke={MEASURED}
                  strokeWidth={1.25}
                  fill="none"
                  vectorEffect="non-scaling-stroke"
                />
                <line
                  x1={0}
                  x2={W}
                  y1={SPEED_BOTTOM}
                  y2={SPEED_BOTTOM}
                  stroke="rgba(255,255,255,0.10)"
                  strokeWidth={1}
                  vectorEffect="non-scaling-stroke"
                />
              </svg>
              <div className="relative mt-1 h-3" aria-hidden>
                {distanceTicks.map((t) => (
                  <span
                    key={t.label}
                    className="v2-num absolute -translate-x-1/2 text-xs text-gray-500"
                    style={{ left: `${t.left}%` }}
                  >
                    {t.label}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>

        <div className="mt-1 flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-gray-400">
          <span className="inline-flex items-center gap-1.5">
            <span aria-hidden className="h-0.5 w-4" style={{ background: SIGNAL }} />
            At the cornering limit
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span aria-hidden className="h-0.5 w-4" style={{ background: MEASURED }} />
            Power limited
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span aria-hidden className="h-0.5 w-4" style={{ background: NEUTRAL }} />
            Braking
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span aria-hidden className="h-0.5 w-4" style={{ background: MEASURED, opacity: 0.5 }} />
            Lateral acceleration, lower trace
          </span>
        </div>

        {/* What the lap was made of, counted from the run's own regime labels */}
        <div className="mt-4">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <p className="text-xs uppercase tracking-[0.14em] text-gray-500">
              What limited the car, node by node
            </p>
            <p className="text-xs text-gray-400">
              <span className="v2-num text-signal">{Math.round(cornerShare * 100)}%</span> of the lap distance
              at the cornering limit
            </p>
          </div>
          <div className="mt-1.5 flex h-2.5 w-full overflow-hidden rounded-sm" aria-hidden>
            <div style={{ width: `${cornerShare * 100}%`, background: SIGNAL }} />
            <div style={{ width: `${powerShare * 100}%`, background: MEASURED }} />
            <div style={{ width: `${brakingShare * 100}%`, background: NEUTRAL }} />
          </div>
          <dl className="mt-3 grid grid-cols-4 gap-2 text-xs">
            {RUN.sector_times_s.map((t, i) => (
              <div key={i} className="rounded border border-hairline bg-carbon px-2 py-1.5">
                <dt className="text-xs uppercase tracking-[0.12em] text-gray-500">S{i + 1}</dt>
                <dd className="v2-num mt-0.5 text-gray-200">{t.toFixed(3)}</dd>
              </div>
            ))}
          </dl>
        </div>

        {/* The run's own record */}
        <dl
          data-testid="apexsim-run-record"
          className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2 rounded border border-hairline bg-carbon p-3 text-xs sm:grid-cols-4"
        >
          {[
            ["Converged", RUN.solver_converged ? "yes" : "no"],
            ["Lap completed", RUN.lap_completed ? "yes" : "no"],
            ["Confidence tier", RUN.confidence_tier],
            ["Inputs measured", `${RUN.measured_input_count} of ${RUN.measured_input_count + RUN.assumed_input_count}`],
          ].map(([k, v]) => (
            <div key={k}>
              <dt className="uppercase tracking-[0.12em] text-gray-500">{k}</dt>
              <dd className="v2-num mt-0.5 text-gray-200">{v}</dd>
            </div>
          ))}
          <div className="col-span-2 sm:col-span-4">
            <dt className="uppercase tracking-[0.12em] text-gray-500">Input manifest hash</dt>
            <dd className="v2-num mt-0.5 break-all text-gray-300">
              {RUN.run_hash.slice(0, 32)}… <span className="text-gray-500">· build {RUN.git_sha.slice(0, 7)}</span>
            </dd>
          </div>
        </dl>
        <p className="mt-2 text-xs leading-relaxed text-gray-500">
          One real solve, exported by{" "}
          <code className="rounded border border-hairline bg-carbon px-1 py-0.5 font-mono">
            scripts/apexsim/export_landing_run.py
          </code>
          . Every input on this preset is a stated class-typical assumption and none is measured,
          which is why the tier reads {RUN.confidence_tier}. The lap is a derived result from
          assumed inputs, and it says so.
        </p>
      </div>
    </article>
  );
}
