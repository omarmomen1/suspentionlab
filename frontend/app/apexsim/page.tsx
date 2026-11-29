"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useAuth } from "../../contexts/AuthContext";
import { getUserPlanLevel } from "../../lib/planGate";
import { mapResultToV2 } from "../../lib/v2/status";
import {
  applySetupOverridesToManifest,
  getApexSimPresets,
  postApexSimCompare,
  postApexSimSensitivity,
  postApexSimSimulate,
  postApexSimTelemetryDiagnose,
  postApexSimTireParse,
  type CompareResponse,
  type ConstraintsIn,
  type DiagnoseResponse,
  type PresetsResponse,
  type SensitivityResponse,
  type SimulateResponse,
  type TireIn,
  type TireParseResponse,
} from "../../lib/apexsimClient";
import StudioShell, { ShellCenter, ShellLeft, ShellRight } from "../../components/v2/StudioShell";
import VerdictRail from "../../components/v2/VerdictRail";
import ErrorCard from "../../components/v2/ErrorCard";
import ApexSimHeader from "../../components/apexsim/ApexSimHeader";
import SetupControlRail from "../../components/apexsim/SetupControlRail";
import CircuitMapPanel from "../../components/apexsim/CircuitMapPanel";
import TelemetryStripPanel from "../../components/apexsim/TelemetryStripPanel";
import BlueprintScrubber from "../../components/apexsim/BlueprintScrubber";
import GgvEnvelopePanel from "../../components/apexsim/GgvEnvelopePanel";
import DamperScopePanel from "../../components/apexsim/DamperScopePanel";
import CompareWhyChainPanel from "../../components/apexsim/CompareWhyChainPanel";
import SensitivitySetupCardPanel from "../../components/apexsim/SensitivitySetupCardPanel";
import TelemetryDiagnosisPanel from "../../components/apexsim/TelemetryDiagnosisPanel";

type CenterTab =
  | "blueprint"
  | "ggv"
  | "damperscope"
  | "compare"
  | "sensitivity"
  | "telemetry";

const TABS: Array<{ id: CenterTab; label: string; proBadge?: boolean }> = [
  { id: "blueprint", label: "Pit-Wall Telemetry & Map" },
  { id: "ggv", label: "GGV & Balance" },
  { id: "damperscope", label: "DamperScope" },
  { id: "compare", label: "Compare & Why Chain" },
  { id: "sensitivity", label: "Sensitivity & Setup Card", proBadge: true },
  { id: "telemetry", label: "Telemetry Diagnosis", proBadge: true },
];

export default function ApexSimStudioPage() {
  const { user } = useAuth();
  const planLevel = getUserPlanLevel(user);
  const canRunSolver = Boolean(user);
  const hasPro = planLevel >= 1;

  const [presets, setPresets] = useState<PresetsResponse | null>(null);
  const [presetsError, setPresetsError] = useState<unknown>(null);
  const [selectedVehicleId, setSelectedVehicleId] = useState<string>("preset-gt3-1300kg");
  const [selectedTrackId, setSelectedTrackId] = useState<string>("ref-spa-francorchamps");
  const [overrides, setOverrides] = useState<Record<string, number>>({});
  const [overrideSource, setOverrideSource] = useState<string>("studio setup adjustment");
  const [activeTab, setActiveTab] = useState<CenterTab>("blueprint");
  const [activeNodeIndex, setActiveNodeIndex] = useState<number>(0);

  // Tire .tir state
  const [tirText, setTirText] = useState<string>("");
  const [tireParseResult, setTireParseResult] = useState<TireParseResponse | null>(null);
  const [tirLoading, setTirLoading] = useState(false);
  const [tirError, setTirError] = useState<string | null>(null);
  const [activeCustomTir, setActiveCustomTir] = useState<string | null>(null);

  // Solver states
  const [simResult, setSimResult] = useState<SimulateResponse | null>(null);
  const [simLoading, setSimLoading] = useState(false);
  const [simError, setSimError] = useState<unknown>(null);

  const [compareResult, setCompareResult] = useState<CompareResponse | null>(null);
  const [compareLoading, setCompareLoading] = useState(false);
  const [compareError, setCompareError] = useState<unknown>(null);

  const [sensitivityResult, setSensitivityResult] = useState<SensitivityResponse | null>(null);
  const [sensitivityLoading, setSensitivityLoading] = useState(false);
  const [sensitivityError, setSensitivityError] = useState<unknown>(null);

  const [diagnoseResult, setDiagnoseResult] = useState<DiagnoseResponse | null>(null);
  const [diagnoseLoading, setDiagnoseLoading] = useState(false);
  const [diagnoseError, setDiagnoseError] = useState<unknown>(null);

  useEffect(() => {
    let cancelled = false;
    getApexSimPresets()
      .then((data) => {
        if (cancelled) return;
        setPresets(data);
        if (
          data.vehicles.length > 0 &&
          !data.vehicles.some((v) => v.vehicle_id === selectedVehicleId)
        ) {
          setSelectedVehicleId(data.vehicles[0].vehicle_id);
        }
      })
      .catch((err) => {
        if (!cancelled) setPresetsError(err);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedVehicleId]);

  const selectedVehicleEntry = useMemo(() => {
    if (!presets) return null;
    return (
      presets.vehicles.find((v) => v.vehicle_id === selectedVehicleId) ??
      presets.vehicles[0] ??
      null
    );
  }, [presets, selectedVehicleId]);

  const activeManifest = useMemo(() => {
    if (!selectedVehicleEntry) return null;
    return applySetupOverridesToManifest(
      selectedVehicleEntry.manifest,
      overrides,
      overrideSource
    );
  }, [selectedVehicleEntry, overrides, overrideSource]);

  const selectedTrack = useMemo(() => {
    if (!presets) return null;
    const byId = presets.tracks.find((t) => t.track_id === selectedTrackId);
    if (byId) return byId;
    return presets.tracks[0] ?? null;
  }, [presets, selectedTrackId]);

  const vehiclePayload = useMemo(() => {
    if (!activeManifest) return { preset_id: selectedVehicleId };
    if (Object.keys(overrides).length === 0) return { preset_id: selectedVehicleId };
    return { manifest: activeManifest };
  }, [activeManifest, overrides, selectedVehicleId]);

  const tirePayload = useMemo((): TireIn | undefined => {
    if (!activeCustomTir) return undefined;
    return { tir_text: activeCustomTir, label: tireParseResult?.tire.label || "custom .tir" };
  }, [activeCustomTir, tireParseResult]);

  const handleSelectVehicle = (id: string) => {
    setSelectedVehicleId(id);
    setOverrides({});
    setSimResult(null);
    setCompareResult(null);
    setSensitivityResult(null);
    setDiagnoseResult(null);
    setActiveNodeIndex(0);
  };

  const handleSelectTrack = (id: string) => {
    setSelectedTrackId(id);
    setSimResult(null);
    setCompareResult(null);
    setSensitivityResult(null);
    setDiagnoseResult(null);
    setActiveNodeIndex(0);
  };

  const handleParseTir = async () => {
    if (!tirText.trim()) return;
    setTirLoading(true);
    setTirError(null);
    try {
      const parsed = await postApexSimTireParse({ tir_text: tirText, label: "uploaded .tir" });
      setTireParseResult(parsed);
      setActiveCustomTir(tirText);
    } catch (err: any) {
      setTirError(err?.message || "Failed to parse .tir file");
    } finally {
      setTirLoading(false);
    }
  };

  const handleRunSimulation = async () => {
    if (!canRunSolver) return;
    setSimLoading(true);
    setSimError(null);
    try {
      const res = await postApexSimSimulate({
        vehicle: vehiclePayload,
        track: { preset_id: selectedTrackId },
        tire_front: tirePayload,
        tire_rear: tirePayload,
      });
      setSimResult(res);
      setActiveNodeIndex(0);
    } catch (err) {
      setSimError(err);
    } finally {
      setSimLoading(false);
    }
  };

  const handleRunCompare = async (
    setupA: Record<string, number>,
    setupB: Record<string, number>
  ) => {
    if (!canRunSolver) return;
    setCompareLoading(true);
    setCompareError(null);
    try {
      const res = await postApexSimCompare({
        vehicle: vehiclePayload,
        track: { preset_id: selectedTrackId },
        tire_front: tirePayload,
        tire_rear: tirePayload,
        setup_a: setupA,
        setup_b: setupB,
      });
      setCompareResult(res);
    } catch (err) {
      setCompareError(err);
    } finally {
      setCompareLoading(false);
    }
  };

  const handleRunSensitivity = async (
    constraints: ConstraintsIn,
    candidate: Record<string, number>
  ) => {
    setSensitivityLoading(true);
    setSensitivityError(null);
    try {
      const res = await postApexSimSensitivity({
        vehicle: vehiclePayload,
        track: { preset_id: selectedTrackId },
        tire_front: tirePayload,
        tire_rear: tirePayload,
        constraints,
        candidate,
      });
      setSensitivityResult(res);
    } catch (err) {
      setSensitivityError(err);
    } finally {
      setSensitivityLoading(false);
    }
  };

  const handleRunDiagnose = async (
    csvText: string,
    synthetic: boolean,
    syntheticSource?: string
  ) => {
    setDiagnoseLoading(true);
    setDiagnoseError(null);
    try {
      const res = await postApexSimTelemetryDiagnose({
        vehicle: vehiclePayload,
        track: { preset_id: selectedTrackId },
        tire_front: tirePayload,
        tire_rear: tirePayload,
        telemetry_csv: csvText,
        synthetic,
        synthetic_source: syntheticSource,
      });
      setDiagnoseResult(res);
    } catch (err) {
      setDiagnoseError(err);
    } finally {
      setDiagnoseLoading(false);
    }
  };

  const handleExportManifestJson = () => {
    if (!simResult) return;
    const blob = new Blob([JSON.stringify(simResult, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `apexsim-${simResult.run.run_hash.slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleExportTraceCsv = () => {
    if (!simResult) return;
    const n = simResult.run.nodes;
    const rows = ["s_m,speed_ms,lat_g,long_g,regime,fz_fl_n,fz_fr_n,fz_rl_n,fz_rr_n,rh_fl_m,rh_fr_m,rh_rl_m,rh_rr_m"];
    for (let i = 0; i < n.speed_ms.length; i++) {
      rows.push(
        [
          n.s_m?.[i] ?? n.index[i],
          n.speed_ms[i],
          n.lat_g[i],
          n.long_g[i],
          n.bottleneck_regime?.[i] ?? "POWER",
          n.corner_loads_n.FL[i],
          n.corner_loads_n.FR[i],
          n.corner_loads_n.RL[i],
          n.corner_loads_n.RR[i],
          n.ride_heights_m.FL[i],
          n.ride_heights_m.FR[i],
          n.ride_heights_m.RL[i],
          n.ride_heights_m.RR[i],
        ].join(",")
      );
    }
    const blob = new Blob([rows.join("\n")], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `apexsim-trace-${simResult.run.run_hash.slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const run = simResult?.run ?? null;
  const verdictStatus = simLoading ? "RUNNING" : run ? mapResultToV2(run) : "NOT_RUN";

  return (
    <div className="min-h-full w-full bg-carbon px-4 pb-8 pt-8 text-white sm:px-6 sm:pt-10">
      <div className="mx-auto flex max-w-[1560px] flex-col gap-4">
        {!hasPro && (
          <div
            data-testid="apexsim-preview-banner"
            className="flex flex-wrap items-center justify-between gap-3 rounded border border-warning/40 bg-panel px-4 py-2.5 text-xs"
          >
            <span className="text-gray-200">
              {user
                ? "Read-only / Baseline Preview (FREE plan): explore published vehicle presets and baseline runs. Upgrade to PRO for custom .tir parsing, Trackside Setup Card sensitivity, and Telemetry Diagnosis."
                : "Public Preset Preview: explore published FSAE & GT3 manifests and 3D reference circuits. Sign in to run live simulations."}
            </span>
            <Link
              href={user ? "/pricing" : "/auth/login"}
              className="rounded border border-signal bg-signal px-3 py-1 font-bold text-carbon hover:bg-[#d6f56e]"
            >
              {user ? "Upgrade to PRO" : "Sign In"}
            </Link>
          </div>
        )}

        <ApexSimHeader
          simResult={simResult}
          activeValidation={selectedVehicleEntry?.validation ?? null}
          isRunning={simLoading}
        />

        {presetsError ? <ErrorCard error={presetsError} context="Loading ApexSim Presets" /> : null}
        {simError ? <ErrorCard error={simError} context="ApexSim Lap Simulation" /> : null}

        <StudioShell defaultPane="canvas">
          <ShellLeft>
            <SetupControlRail
              presets={presets}
              selectedVehicleId={selectedVehicleId}
              selectedTrackId={selectedTrackId}
              overrides={overrides}
              activeManifest={activeManifest}
              tireParseResult={tireParseResult}
              tirText={tirText}
              tirError={tirError}
              tirLoading={tirLoading}
              simLoading={simLoading}
              canRunSolver={canRunSolver}
              onSelectVehicle={handleSelectVehicle}
              onSelectTrack={handleSelectTrack}
              onChangeOverride={(k, v) => {
                setOverrideSource("studio setup adjustment");
                setOverrides((prev) => ({ ...prev, [k]: v }));
              }}
              onApplyBatchOverrides={(batch, sourceLabel) => {
                if (sourceLabel) setOverrideSource(sourceLabel);
                setOverrides((prev) => ({ ...prev, ...batch }));
              }}
              onResetOverrides={() => {
                setOverrides({});
                setOverrideSource("studio setup adjustment");
              }}
              onTirTextChange={setTirText}
              onParseTir={handleParseTir}
              onClearCustomTir={() => {
                setActiveCustomTir(null);
                setTireParseResult(null);
              }}
              onRunSimulation={handleRunSimulation}
            />
          </ShellLeft>

          <ShellCenter className="gap-3">
            {/* Workspace Tab Bar + Export Toolbar */}
            <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-hairline bg-panel p-1.5">
              <nav aria-label="ApexSim Studio Tabs" className="flex flex-wrap gap-1">
                {TABS.map((tab) => {
                  const active = activeTab === tab.id;
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      data-testid={`apexsim-tab-${tab.id}`}
                      onClick={() => setActiveTab(tab.id)}
                      className={`flex items-center gap-1.5 rounded px-3 py-1.5 text-xs font-semibold transition-colors ${
                        active
                          ? "bg-signal text-carbon"
                          : "text-gray-300 hover:bg-carbon hover:text-white"
                      }`}
                    >
                      <span>{tab.label}</span>
                      {tab.proBadge && (
                        <span
                          className={`rounded px-1.5 py-0.5 text-xs font-mono ${
                            active ? "bg-carbon/20 text-carbon" : "bg-warning/15 text-warning"
                          }`}
                        >
                          PRO
                        </span>
                      )}
                    </button>
                  );
                })}
              </nav>

              {simResult && (
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={handleExportManifestJson}
                    className="rounded border border-hairline bg-carbon px-2.5 py-1 text-xs font-mono text-gray-200 hover:border-signal hover:text-signal"
                  >
                    Export JSON
                  </button>
                  <button
                    type="button"
                    onClick={handleExportTraceCsv}
                    className="rounded border border-hairline bg-carbon px-2.5 py-1 text-xs font-mono text-gray-200 hover:border-signal hover:text-signal"
                  >
                    Export CSV
                  </button>
                </div>
              )}
            </div>

            {activeTab === "blueprint" && (
              <div className="space-y-4">
                <CircuitMapPanel
                  simResult={simResult}
                  selectedTrack={selectedTrack}
                  activeNodeIndex={activeNodeIndex}
                  onSelectNodeIndex={setActiveNodeIndex}
                />
                <TelemetryStripPanel
                  simResult={simResult}
                  activeNodeIndex={activeNodeIndex}
                  onSelectNodeIndex={setActiveNodeIndex}
                />
                <BlueprintScrubber
                  simResult={simResult}
                  selectedTrack={selectedTrack}
                  activeNodeIndex={activeNodeIndex}
                  onSelectNodeIndex={setActiveNodeIndex}
                />

                {run && (
                  <section className="rounded border border-hairline bg-panel p-4">
                    <h3 className="font-[var(--font-display)] text-sm font-bold uppercase tracking-wider text-white">
                      Sector Breakdown ({simResult?.track.name})
                    </h3>
                    <div className="mt-3 grid grid-cols-2 gap-2 lg:grid-cols-4">
                      {run.sector_times_s.map((st, idx) => (
                        <div
                          key={idx}
                          className="rounded border border-hairline bg-carbon p-3 text-xs font-mono tabular-nums"
                        >
                          <div className="text-gray-400">
                            SECTOR {idx + 1} (s={run.sector_edges_s[idx]?.toFixed(0) ?? 0} m)
                          </div>
                          <div className="mt-1 text-base font-bold text-white">
                            {Number.isFinite(st) ? `${st.toFixed(3)} s` : "Not available"}
                          </div>
                        </div>
                      ))}
                    </div>
                  </section>
                )}
              </div>
            )}

            {activeTab === "ggv" && (
              <GgvEnvelopePanel simResult={simResult} activeNodeIndex={activeNodeIndex} />
            )}

            {activeTab === "damperscope" && <DamperScopePanel simResult={simResult} />}

            {activeTab === "compare" && (
              <CompareWhyChainPanel
                activeManifest={activeManifest}
                compareResult={compareResult}
                compareLoading={compareLoading}
                compareError={compareError}
                canRunSolver={canRunSolver}
                onRunCompare={handleRunCompare}
              />
            )}

            {activeTab === "sensitivity" && (
              <SensitivitySetupCardPanel
                sensitivityResult={sensitivityResult}
                loading={sensitivityLoading}
                error={sensitivityError}
                onRunSensitivity={handleRunSensitivity}
              />
            )}

            {activeTab === "telemetry" && (
              <TelemetryDiagnosisPanel
                diagnoseResult={diagnoseResult}
                loading={diagnoseLoading}
                error={diagnoseError}
                onRunDiagnose={handleRunDiagnose}
              />
            )}
          </ShellCenter>

          <ShellRight>
            <VerdictRail
              status={verdictStatus}
              statusLabel={run ? (run.solver_converged ? "Converged" : "Failed") : "Not run"}
              solverVersion="ApexSim 2.0"
              runId={run ? run.run_hash.slice(0, 12) : null}
              inputSha256={run?.run_hash ?? selectedVehicleEntry?.validation.run_hash ?? null}
              heroes={[
                { label: "Lap Time", value: run?.lap_time_s ?? null, unit: "s", decimals: 3 },
                { label: "Peak Lateral Accel", value: run?.peak_lat_g ?? null, unit: "g", decimals: 2 },
                {
                  label: "Min Plank Clearance",
                  value: run ? run.min_ground_clearance_m * 1000 : null,
                  unit: "mm",
                  decimals: 2,
                },
                {
                  label: "Min Bumpstop Margin",
                  value: run ? run.min_bumpstop_margin_m * 1000 : null,
                  unit: "mm",
                  decimals: 2,
                },
                {
                  label: "Understeer Gradient",
                  value: run?.understeer_gradient_deg_per_g ?? null,
                  unit: "deg/g",
                  decimals: 2,
                },
                {
                  label: "LLTD Front / Aero Front",
                  value: run
                    ? `${(run.lltd_used * 100).toFixed(1)}% / ${(run.aero_balance_front * 100).toFixed(1)}%`
                    : null,
                },
                {
                  label: "Conservation Check",
                  value: simResult?.conservation?.verdict ?? null,
                },
              ]}
              action={{
                label: canRunSolver ? "Run Coupled Solve" : "Sign In Required",
                onClick: handleRunSimulation,
                loading: simLoading,
                disabled: !canRunSolver || !activeManifest,
              }}
            />
          </ShellRight>
        </StudioShell>
      </div>
    </div>
  );
}
