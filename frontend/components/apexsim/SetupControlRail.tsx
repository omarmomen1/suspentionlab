"use client";

import React, { useState } from "react";
import { DEFAULT_VEHICLE_ID, useWorkspace } from "../../contexts/WorkspaceContext";
import PlanGate from "../PlanGate";
import {
  mapWorkspaceToApexSimOverrides,
  type PresetsResponse,
  type TireParseResponse,
  type VehicleTruthManifest,
} from "../../lib/apexsimClient";
import type { DriveLayout } from "../../lib/driveLayout";

export interface SetupControlRailProps {
  presets: PresetsResponse | null;
  selectedVehicleId: string;
  selectedTrackId: string;
  overrides: Record<string, number>;
  activeManifest: VehicleTruthManifest | null;
  tireParseResult: TireParseResponse | null;
  tirText: string;
  tirError: string | null;
  tirLoading: boolean;
  simLoading: boolean;
  canRunSolver: boolean;
  driveLayout: DriveLayout | "PRESET";
  driveSplit: string;
  onChangeDriveLayout: (layout: DriveLayout | "PRESET") => void;
  onChangeDriveSplit: (value: string) => void;
  onSelectVehicle: (id: string) => void;
  onSelectTrack: (id: string) => void;
  onChangeOverride: (key: string, value: number) => void;
  onApplyBatchOverrides: (
    batch: Record<string, number>,
    sourceLabel?: string,
    origin?: "user" | "workspace"
  ) => void;
  onResetOverrides: () => void;
  onTirTextChange: (text: string) => void;
  onParseTir: () => void;
  onClearCustomTir: () => void;
  onRunSimulation: () => void;
}

interface EditableField {
  key: string;
  label: string;
  unit: string;
  step: number;
  min: number;
  max: number;
}

const EDITABLE_FIELDS: EditableField[] = [
  { key: "spring_rate_front_n_per_m", label: "Front Spring Rate", unit: "N/m", step: 5000, min: 15000, max: 600000 },
  { key: "spring_rate_rear_n_per_m", label: "Rear Spring Rate", unit: "N/m", step: 5000, min: 15000, max: 600000 },
  { key: "roll_stiffness_front_nm_per_rad", label: "Front Roll / ARB", unit: "Nm/rad", step: 50, min: 100, max: 6000 },
  { key: "roll_stiffness_rear_nm_per_rad", label: "Rear Roll / ARB", unit: "Nm/rad", step: 50, min: 100, max: 6000 },
  { key: "ride_height_front_m", label: "Static Ride Height F", unit: "m", step: 0.002, min: 0.015, max: 0.15 },
  { key: "ride_height_rear_m", label: "Static Ride Height R", unit: "m", step: 0.002, min: 0.015, max: 0.15 },
  { key: "camber_front_rad", label: "Static Camber Front", unit: "rad", step: 0.005, min: -0.10, max: 0.02 },
  { key: "camber_rear_rad", label: "Static Camber Rear", unit: "rad", step: 0.005, min: -0.10, max: 0.02 },
  { key: "aero_cla_front_m2", label: "Front Aero ClA", unit: "m²", step: 0.05, min: 0.0, max: 6.0 },
  { key: "aero_cla_rear_m2", label: "Rear Aero ClA", unit: "m²", step: 0.05, min: 0.0, max: 6.0 },
];

const FALLBACK_TRACK_OPTIONS = [
  { id: "ref-spa-francorchamps", label: "Spa-Francorchamps GP (7004 m)" },
  { id: "ref-silverstone-gp", label: "Silverstone GP (5891 m)" },
  { id: "ref-monza-gp", label: "Monza GP (5793 m)" },
  { id: "ref-fsae-endurance", label: "FSAE Endurance Technical Loop (1450 m)" },
  { id: "ref-elevation-circuit", label: "Reference Elevation Circuit (1366 m)" },
  { id: "ref-flat-skidpad-40m", label: "Flat Skidpad R=40 m (251 m)" },
];

export default function SetupControlRail({
  presets,
  selectedVehicleId,
  selectedTrackId,
  overrides,
  activeManifest,
  tireParseResult,
  tirText,
  tirError,
  tirLoading,
  simLoading,
  canRunSolver,
  driveLayout,
  driveSplit,
  onChangeDriveLayout,
  onChangeDriveSplit,
  onSelectVehicle,
  onSelectTrack,
  onChangeOverride,
  onApplyBatchOverrides,
  onResetOverrides,
  onTirTextChange,
  onParseTir,
  onClearCustomTir,
  onRunSimulation,
}: SetupControlRailProps) {
  const { vehicle: wsVehicle, setup: wsSetup } = useWorkspace();
  const [tirOpen, setTirOpen] = useState(true);

  const handleLoadWorkspaceVehicle = () => {
    // The owner's own car is user input; the built-in example is not. Stamping the
    // example as user input would make placeholder numbers read as theirs.
    // The built-in starting car is not the owner's; anything else in the garage is.
    const ownerSupplied = wsVehicle?.id !== undefined && wsVehicle.id !== DEFAULT_VEHICLE_ID;
    const mapped = mapWorkspaceToApexSimOverrides(wsVehicle, wsSetup, ownerSupplied);
    onApplyBatchOverrides(
      mapped,
      `Workspace Vehicle: ${wsVehicle?.name || "Active"} / ${wsSetup?.name || "Setup"}`,
      ownerSupplied ? "user" : "workspace"
    );
  };

  const handleTirFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const text = await file.text();
    onTirTextChange(text);
  };

  const trackOptions =
    presets?.tracks && presets.tracks.length > 0
      ? presets.tracks.map((t, idx) => ({
          id: t.track_id ?? FALLBACK_TRACK_OPTIONS[idx]?.id ?? t.name,
          label: `${t.name} (${t.length_m.toFixed(0)} m)`,
        }))
      : FALLBACK_TRACK_OPTIONS;

  return (
    <aside
      data-testid="setup-control-rail"
      className="flex w-full flex-col gap-3 rounded border border-hairline bg-panel p-4"
    >
      <div className="flex items-center justify-between border-b border-hairline pb-2">
        <h2 className="font-[var(--font-display)] text-sm font-bold uppercase tracking-wider text-white">
          Setup Control Rail
        </h2>
        {Object.keys(overrides).length > 0 && (
          <button
            type="button"
            onClick={onResetOverrides}
            className="text-xs font-mono text-warning hover:underline"
          >
            Reset ({Object.keys(overrides).length})
          </button>
        )}
      </div>

      {/* Vehicle Preset & Workspace Import */}
      <div className="space-y-2.5">
        <div>
          <label htmlFor="apexsim-vehicle-select" className="block text-xs font-semibold text-gray-300">
            Vehicle Baseline Preset
          </label>
          <select
            id="apexsim-vehicle-select"
            value={selectedVehicleId}
            onChange={(e) => onSelectVehicle(e.target.value)}
            className="mt-1 w-full rounded border border-hairline bg-carbon px-2.5 py-2 text-xs text-white focus:border-signal focus:outline-none"
          >
            {(presets?.vehicles ?? []).map((v) => (
              <option key={v.vehicle_id} value={v.vehicle_id}>
                {v.label} ({v.validation.confidence_tier})
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="apexsim-drive-layout" className="block text-xs font-semibold text-gray-300">
            Drive Layout
          </label>
          <select
            id="apexsim-drive-layout"
            value={driveLayout}
            onChange={(e) => onChangeDriveLayout(e.target.value as DriveLayout | "PRESET")}
            className="mt-1 w-full rounded border border-hairline bg-carbon px-2.5 py-2 text-xs text-white focus:border-signal focus:outline-none"
          >
            <option value="PRESET">
              As the manifest states
              {activeManifest?.drive ? ` (${activeManifest.drive.layout})` : " (none stated)"}
            </option>
            <option value="FWD">Front-wheel drive</option>
            <option value="RWD">Rear-wheel drive</option>
            <option value="AWD">All-wheel drive</option>
          </select>
          {driveLayout === "AWD" && (
            <div className="mt-1.5">
              <label htmlFor="apexsim-drive-split" className="block text-xs text-gray-400">
                Front share of drive force (0&ndash;1, optional)
              </label>
              <input
                id="apexsim-drive-split"
                type="number"
                step={0.05}
                min={0.01}
                max={0.99}
                value={driveSplit}
                onChange={(e) => onChangeDriveSplit(e.target.value)}
                placeholder="not stated"
                className="mt-1 w-full rounded border border-hairline bg-carbon px-2.5 py-1.5 font-mono text-xs text-white focus:border-signal focus:outline-none"
              />
              <p className="mt-1 text-xs leading-snug text-zinc-500">
                Left empty, the run gives the drive force the best case both axles can take and
                reports that as an upper bound. A split you type is recorded as your own input.
              </p>
            </div>
          )}
          <p className="mt-1 text-xs leading-snug text-zinc-500">
            Sets which axle&rsquo;s remaining grip limits acceleration. Steady-state lateral grip does
            not depend on it.
          </p>
        </div>

        <button
          type="button"
          data-testid="load-workspace-vehicle-btn"
          onClick={handleLoadWorkspaceVehicle}
          className="w-full rounded border border-measured/50 bg-measured/10 px-3 py-1.5 text-xs font-semibold text-measured transition-colors hover:bg-measured/20"
        >
          Load Active Workspace Vehicle
        </button>

        <div>
          <label htmlFor="apexsim-track-select" className="block text-xs font-semibold text-gray-300">
            3D Reference Circuit
          </label>
          <select
            id="apexsim-track-select"
            value={selectedTrackId}
            onChange={(e) => onSelectTrack(e.target.value)}
            className="mt-1 w-full rounded border border-hairline bg-carbon px-2.5 py-2 text-xs text-white focus:border-signal focus:outline-none"
          >
            {trackOptions.map((opt) => (
              <option key={opt.id} value={opt.id}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Primary Solve CTA */}
      <button
        type="button"
        data-testid="run-apexsim-btn"
        onClick={onRunSimulation}
        disabled={simLoading || !activeManifest || !canRunSolver}
        className="w-full rounded border border-signal bg-signal px-4 py-2.5 text-sm font-bold text-carbon transition-colors hover:bg-[#d6f56e] disabled:cursor-not-allowed disabled:border-zinc-700 disabled:bg-zinc-800/90 disabled:text-zinc-400"
      >
        {simLoading
          ? "Solving Lap..."
          : canRunSolver
            ? "Run Coupled Lap Solve"
            : "Sign in to Solve (Read-Only Preview)"}
      </button>

      {/* Setup Parameter Controls */}
      <div className="space-y-2 border-t border-hairline pt-3">
        <div className="text-xs font-semibold uppercase tracking-wider text-gray-400">
          Chassis, Aero &amp; Kinematics
        </div>
        <div className="space-y-2 pr-1">
          {EDITABLE_FIELDS.map((field) => {
            const q = activeManifest?.quantities[field.key];
            const currentVal = overrides[field.key] ?? q?.value ?? 0;
            const provenance = q?.provenance ?? "ASSUMED_DEFAULT";
            const badgeCls =
              provenance === "USER_INPUT"
                ? "text-measured"
                : provenance === "PUBLISHED_REF" || provenance === "MEASURED"
                  ? "text-verified"
                  : "text-warning";
            return (
              <div key={field.key} className="rounded border border-hairline bg-carbon p-2">
                <div className="flex items-center justify-between gap-1">
                  <label htmlFor={`param-${field.key}`} className="text-xs font-medium text-gray-200">
                    {field.label}
                  </label>
                  <span className={`text-xs font-mono ${badgeCls}`} title={`Provenance: ${provenance}`}>
                    {provenance === "ASSUMED_DEFAULT" ? "ASSUMED" : provenance}
                  </span>
                </div>
                <div className="mt-1 flex items-center gap-2">
                  <input
                    id={`param-${field.key}`}
                    type="number"
                    step={field.step}
                    min={field.min}
                    max={field.max}
                    value={Number.isFinite(currentVal) ? currentVal : 0}
                    onChange={(e) => {
                      const next = parseFloat(e.target.value);
                      if (Number.isFinite(next)) onChangeOverride(field.key, next);
                    }}
                    className="w-full rounded border border-hairline bg-panel px-2 py-1 text-xs font-mono tabular-nums text-white focus:border-signal focus:outline-none"
                  />
                  <span className="shrink-0 text-xs font-mono text-gray-400">{field.unit}</span>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Real .tir Tire Uploader (PRO gated) */}
      <div className="border-t border-hairline pt-3">
        <button
          type="button"
          onClick={() => setTirOpen((v) => !v)}
          className="flex w-full items-center justify-between text-xs font-semibold uppercase tracking-wider text-gray-200 hover:text-signal"
        >
          <span>Pacejka .tir Tire Uploader</span>
          <span className="font-mono text-signal">{tirOpen ? "−" : "+"}</span>
        </button>

        {tirOpen && (
          <div className="mt-3 space-y-2.5">
            <PlanGate required="PRO" feature="Custom .tir Parsing">
              <div className="space-y-2 rounded border border-hairline bg-carbon p-2.5">
                <label className="block text-xs text-gray-300">
                  Upload or paste Pacejka MF 5.2 / 6.1 / 6.2 `.tir`
                  <input
                    type="file"
                    accept=".tir,.txt"
                    onChange={handleTirFile}
                    className="mt-1.5 block w-full text-xs text-gray-300 file:mr-2 file:rounded file:border file:border-hairline file:bg-panel file:px-2 file:py-1 file:text-xs file:text-white"
                  />
                </label>
                <textarea
                  rows={4}
                  value={tirText}
                  onChange={(e) => onTirTextChange(e.target.value)}
                  placeholder="[MODEL] FITTYP = 62 ..."
                  className="w-full rounded border border-hairline bg-panel p-2 text-xs font-mono text-gray-200 focus:border-signal focus:outline-none"
                />
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    data-testid="parse-tir-btn"
                    onClick={onParseTir}
                    disabled={tirLoading || !tirText.trim()}
                    className="flex-1 rounded border border-signal bg-signal px-3 py-1.5 text-xs font-bold text-carbon hover:bg-[#d6f56e] disabled:opacity-40"
                  >
                    {tirLoading ? "Parsing..." : "Parse .tir"}
                  </button>
                  {tireParseResult && (
                    <button
                      type="button"
                      onClick={onClearCustomTir}
                      className="rounded border border-hairline bg-panel px-2.5 py-1.5 text-xs text-gray-300 hover:text-white"
                    >
                      Clear
                    </button>
                  )}
                </div>
                {tirError && <p className="text-xs text-fault">{tirError}</p>}

                {tireParseResult && (
                  <div data-testid="tir-curve-preview" className="space-y-2 border-t border-hairline pt-2">
                    <div className="text-xs font-mono text-verified">
                      {tireParseResult.tire.mf_version} · Fz0={tireParseResult.tire.nominal_load_n} N
                    </div>
                    <svg viewBox="0 0 260 120" className="h-28 w-full rounded border border-hairline bg-panel">
                      {tireParseResult.curves.map((curve, idx) => {
                        const colors = ["#57C8DC", "#C8F04B", "#FFB84D"];
                        const maxFy = Math.max(
                          1,
                          ...tireParseResult.curves.flatMap((c) => c.fy_n.map((v) => Math.abs(v)))
                        );
                        const d = curve.alpha_rad
                          .map((a, i) => {
                            const x = 130 + (a / 0.3) * 115;
                            const y = 60 - (curve.fy_n[i] / maxFy) * 50;
                            return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
                          })
                          .join(" ");
                        return (
                          <path
                            key={curve.fz_n}
                            d={d}
                            fill="none"
                            stroke={colors[idx % colors.length]}
                            strokeWidth="1.75"
                          />
                        );
                      })}
                      <line x1="10" y1="60" x2="250" y2="60" stroke="#374151" strokeWidth="1" />
                      <line x1="130" y1="10" x2="130" y2="110" stroke="#374151" strokeWidth="1" />
                    </svg>
                    <div className="space-y-1 text-xs font-mono">
                      {tireParseResult.curves.map((c) => (
                        <div key={c.fz_n} className="flex justify-between text-gray-300">
                          <span>Fz={c.fz_n.toFixed(0)}N</span>
                          <span>
                            Cα={(c.cornering_stiffness_n_per_rad / 1000).toFixed(1)} kN/rad · Ellipse=(
                            {c.friction_ellipse_n[0].toFixed(0)}, {c.friction_ellipse_n[1].toFixed(0)})N
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </PlanGate>
          </div>
        )}
      </div>
    </aside>
  );
}
