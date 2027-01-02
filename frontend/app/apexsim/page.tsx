"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useAuth } from "../../contexts/AuthContext";
import { asProblem } from "../../lib/apiProblem";
import { useClearEndedSession } from "../../hooks/useClearEndedSession";
import { getUserPlanLevel } from "../../lib/planGate";
import { mapResultToV2 } from "../../lib/v2/status";
import {
  apexsimVehiclePayload,
  applySetupOverridesToManifest,
  type OverrideOrigin,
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
import StudioCockpit, { CockpitNumber } from "../../components/studio/StudioShell";
import PanelChips from "../../components/studio/PanelChips";
import StudioCard from "../../components/studio/StudioCard";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { APEXSIM_INVENTORY, APEXSIM_NUMBERS, APEXSIM_PANELS } from "../../components/studio/inventories";
import { cockpitNumberIds, panelClassName, panelVisibility } from "../../components/studio/viewMode";
import VerdictRail from "../../components/v2/VerdictRail";
import ErrorCard from "../../components/v2/ErrorCard";
import QuotaNotice from "../../components/apexsim/QuotaNotice";
import { apexSimQuotaRefusal, apexSimRunActionState } from "../../lib/apexsimQuota";
import ApexSimHeader from "../../components/apexsim/ApexSimHeader";
import AeroModelRangeNotice, { aeroModelRangeRows } from "../../components/apexsim/AeroModelRangeNotice";
import DriveLayoutNotice from "../../components/apexsim/DriveLayoutNotice";
import { applyDriveToManifest, driveLayoutLabel, type DriveLayout } from "../../lib/driveLayout";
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

/**
 * The verdict rail's words for the current run.
 *
 * Exported so the property "a run whose solver did not converge never reads as verified" can be
 * pinned against this page rather than against a copy of its logic.
 */
export function verdictLabelFor(
  simLoading: boolean,
  run: { solver_converged: boolean } | null,
): string {
  if (simLoading) return "Running";
  if (!run) return "Not run";
  return run.solver_converged ? "Converged" : "Failed";
}

export default function ApexSimStudioPage() {
  const { user } = useAuth();
  const planLevel = getUserPlanLevel(user);
  const canRunSolver = Boolean(user);
  const hasPro = planLevel >= 1;

  const [presets, setPresets] = useState<PresetsResponse | null>(null);
  const [presetsError, setPresetsError] = useState<unknown>(null);
  const [selectedVehicleId, setSelectedVehicleId] = useState<string>("preset-gt3-1300kg");
  // "PRESET" keeps whatever the manifest states; any other value is the engineer telling this
  // run which axle drives, which the backend records as USER_INPUT.
  const [driveLayout, setDriveLayout] = useState<DriveLayout | "PRESET">("PRESET");
  const [driveSplit, setDriveSplit] = useState<string>("");
  const [selectedTrackId, setSelectedTrackId] = useState<string>("ref-spa-francorchamps");
  const [overrides, setOverrides] = useState<Record<string, number>>({});
  const [overrideSource, setOverrideSource] = useState<string>("studio setup adjustment");
  // Which overrides the user typed, and which were loaded from the workspace.
  // Loaded workspace values are example defaults, not the user's measurements.
  const [overrideOrigins, setOverrideOrigins] = useState<Record<string, OverrideOrigin>>({});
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
  // The monthly allowance is spent: a refusal, not an error. Kept apart from simError so
  // it renders as its own notice with no retry button - the refusal is permanent for the
  // month, and a Retry next to it would be a button that cannot work.
  // `at` is what makes a second refusal a new event: the notice remounts and scrolls itself back
  // into view, so a repeat is never silent even when the sentence is identical to the last one.
  const [quotaRefusal, setQuotaRefusal] = useState<{ sentence: string; at: number } | null>(null);
  // A successful re-auth clears the ended-session card at that moment, not at the next run.
  useClearEndedSession(asProblem(simError), () => setSimError(null));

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
    const withOverrides = applySetupOverridesToManifest(
      selectedVehicleEntry.manifest,
      overrides,
      overrideSource,
      overrideOrigins
    );
    if (driveLayout === "PRESET") return withOverrides;
    const parsed = Number(driveSplit);
    return applyDriveToManifest(
      withOverrides,
      driveLayout,
      driveSplit.trim() !== "" && Number.isFinite(parsed) ? parsed : null
    );
  }, [selectedVehicleEntry, overrides, overrideSource, overrideOrigins, driveLayout, driveSplit]);

  const selectedTrack = useMemo(() => {
    if (!presets) return null;
    const byId = presets.tracks.find((t) => t.track_id === selectedTrackId);
    if (byId) return byId;
    return presets.tracks[0] ?? null;
  }, [presets, selectedTrackId]);

  const vehiclePayload = useMemo(
    () => apexsimVehiclePayload(activeManifest, overrides, driveLayout !== "PRESET", selectedVehicleId),
    [activeManifest, overrides, selectedVehicleId, driveLayout]
  );

  const tirePayload = useMemo((): TireIn | undefined => {
    if (!activeCustomTir) return undefined;
    return { tir_text: activeCustomTir, label: tireParseResult?.tire.label || "custom .tir" };
  }, [activeCustomTir, tireParseResult]);

  const handleSelectVehicle = (id: string) => {
    setSelectedVehicleId(id);
    setOverrides({});
    setDriveLayout("PRESET");
    setDriveSplit("");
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
    setQuotaRefusal(null);
    try {
      const res = await postApexSimSimulate({
        vehicle: vehiclePayload,
        track: { preset_id: selectedTrackId },
        tire_front: tirePayload,
        tire_rear: tirePayload,
      });
      setSimResult(res);
      setLastRunAt(new Date().toISOString().slice(0, 19).replace("T", " "));
      setActiveNodeIndex(0);
    } catch (err) {
      const refusal = apexSimQuotaRefusal(err);
      if (refusal) {
        setQuotaRefusal({ sentence: refusal.sentence, at: Date.now() });
      } else {
        setSimError(err);
      }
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
      const refusal = apexSimQuotaRefusal(err);
      if (refusal) {
        setQuotaRefusal({ sentence: refusal.sentence, at: Date.now() });
      } else {
        setCompareError(err);
      }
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
      const refusal = apexSimQuotaRefusal(err);
      if (refusal) {
        setQuotaRefusal({ sentence: refusal.sentence, at: Date.now() });
      } else {
        setSensitivityError(err);
      }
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
  // The same words the verdict rail has always used, so the cockpit cannot say "Not run"
  // over a solved lap: the pill colour comes from the state, the words from the run.
  const verdictLabel = verdictLabelFor(simLoading, run);

  // Layer state for this page: compact / full data and the pinned panels and numbers.
  const layers = useStudioLayers("apexsim");
  const visibility = panelVisibility(
    layers.mode,
    APEXSIM_PANELS,
    layers.pinned,
    PANEL_FOR_TAB[activeTab],
  );
  const cockpitNumbers = cockpitNumberIds(APEXSIM_NUMBERS, layers.pinned)
    .map((id) => cockpitNumberValue(id, run, simResult))
    .filter((n): n is CockpitNumber => Boolean(n));

  const showPanel = (panelId: string) => {
    const tab = (Object.keys(PANEL_FOR_TAB) as CenterTab[]).find(
      (candidate) => PANEL_FOR_TAB[candidate] === panelId,
    );
    if (!tab) return;
    setActiveTab(tab);
    if (layers.mode === "full" && typeof document !== "undefined") {
      document.getElementById(`panel-${panelId}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  const panelBody = (tab: CenterTab) => {
    if (tab === "blueprint") {
      return (
        <div className="space-y-4">
          <AeroModelRangeNotice range={simResult?.aero_model_range ?? null} />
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
      );
    }
    if (tab === "ggv") return <GgvEnvelopePanel simResult={simResult} activeNodeIndex={activeNodeIndex} />;
    if (tab === "damperscope") return <DamperScopePanel simResult={simResult} />;
    if (tab === "compare") {
      return (
        <CompareWhyChainPanel
          activeManifest={activeManifest}
          compareResult={compareResult}
          compareLoading={compareLoading}
          compareError={compareError}
          canRunSolver={canRunSolver}
          onRunCompare={handleRunCompare}
        />
      );
    }
    if (tab === "sensitivity") {
      return (
        <SensitivitySetupCardPanel
          sensitivityResult={sensitivityResult}
          loading={sensitivityLoading}
          error={sensitivityError}
          onRunSensitivity={handleRunSensitivity}
        />
      );
    }
    return (
      <TelemetryDiagnosisPanel
        diagnoseResult={diagnoseResult}
        loading={diagnoseLoading}
        error={diagnoseError}
        onRunDiagnose={handleRunDiagnose}
      />
    );
  };

  const [lastRunAt, setLastRunAt] = useState<string | null>(null);
  const [provenanceOpen, setProvenanceOpen] = useState(false);

  const fmtQuantity = (key: string): string => {
    const q = activeManifest?.quantities?.[key];
    if (!q || !Number.isFinite(q.value)) return "\u2014";
    return new Intl.NumberFormat("en-US", { maximumFractionDigits: 3 }).format(q.value);
  };

  // The right-hand column carries the setup the lap was actually solved on, not a short
  // summary. Every row is read out of the manifest, so a value this run does not have is
  // dropped rather than shown as a dash or a guess.
  const manifestValue = (key: string, scale = 1): string | null => {
    const q = activeManifest?.quantities?.[key];
    if (!q || !Number.isFinite(q.value)) return null;
    return new Intl.NumberFormat("en-US", { maximumFractionDigits: 3 }).format(q.value * scale);
  };
  const setupRow = (
    label: string,
    key: string,
    unit: string,
    scale = 1,
  ): { label: string; value: string; unit: string } | null => {
    const value = manifestValue(key, scale);
    return value === null ? null : { label, value, unit };
  };
  const radToDeg = 180 / Math.PI;
  const apexNumbersRows = [
    setupRow("Mass", "mass_kg", "kg"),
    setupRow("Unsprung mass", "unsprung_mass_kg", "kg"),
    setupRow("Wheelbase", "wheelbase_m", "m"),
    setupRow("CG height", "cg_height_m", "m"),
    setupRow("Track width F", "track_width_front_m", "m"),
    setupRow("Track width R", "track_width_rear_m", "m"),
    setupRow("Weight dist front", "weight_dist_front", "%", 100),
    setupRow("Front spring", "spring_rate_front_n_per_m", "N/m"),
    setupRow("Rear spring", "spring_rate_rear_n_per_m", "N/m"),
    setupRow("Front roll / ARB", "roll_stiffness_front_nm_per_rad", "Nm/rad"),
    setupRow("Rear roll / ARB", "roll_stiffness_rear_nm_per_rad", "Nm/rad"),
    setupRow("Ride height F", "ride_height_front_m", "m"),
    setupRow("Ride height R", "ride_height_rear_m", "m"),
    setupRow("Camber F", "camber_front_rad", "deg", radToDeg),
    setupRow("Camber R", "camber_rear_rad", "deg", radToDeg),
    setupRow("Damper bump F", "damper_bump_front_n_s_per_m", "N s/m"),
    setupRow("Damper rebound F", "damper_rebound_front_n_s_per_m", "N s/m"),
    setupRow("Damper bump R", "damper_bump_rear_n_s_per_m", "N s/m"),
    setupRow("Damper rebound R", "damper_rebound_rear_n_s_per_m", "N s/m"),
    setupRow("Aero ClA front", "aero_cla_front_m2", "m2"),
    setupRow("Aero ClA rear", "aero_cla_rear_m2", "m2"),
    setupRow("Aero CdA", "aero_cda_m2", "m2"),
    setupRow("Bumpstop travel F", "bumpstop_travel_front_m", "m"),
    setupRow("Bumpstop travel R", "bumpstop_travel_rear_m", "m"),
  ].filter((r): r is { label: string; value: string; unit: string } => r !== null);

  return (
    <StudioCockpit
      pageId="apexsim"
      title="ApexSim"
      subtitle="Coupled 3D lap · Pacejka tires · conservation audit"
      status={{
        label: verdictLabel,
        tone:
          verdictStatus === "VERIFIED"
            ? "ok"
            : verdictStatus === "FAILED"
              ? "bad"
              : verdictStatus === "WARNING" || verdictStatus === "OUT_OF_DOMAIN"
                ? "warn"
                : "idle",
      }}
      numbers={cockpitNumbers}
      primaryAction={{
        // A spent allowance is its own state, not a disabled idle button: the label says why and
        // the title carries the API's sentence, so a second tap cannot look like a broken app.
        ...apexSimRunActionState({
          signedIn: canRunSolver,
          manifestReady: Boolean(activeManifest),
          refusal: quotaRefusal,
        }),
        onClick: handleRunSimulation,
        loading: simLoading,
      }}
      onReset={
        Object.keys(overrides).length > 0
          ? () => {
              setOverrides({});
              setOverrideSource("studio setup adjustment");
            }
          : undefined
      }
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      methodLabel="Pacejka MF 5.2"
      secondaryActions={
        <>
          <button
            type="button"
            onClick={handleExportManifestJson}
            disabled={!simResult}
            className="rounded border border-hairline bg-carbon px-2.5 py-1 font-mono text-xs text-gray-200 hover:border-signal hover:text-signal disabled:opacity-40"
          >
            Export JSON
          </button>
          <button
            type="button"
            onClick={handleExportTraceCsv}
            disabled={!simResult}
            className="rounded border border-hairline bg-carbon px-2.5 py-1 font-mono text-xs text-gray-200 hover:border-signal hover:text-signal disabled:opacity-40"
          >
            Export CSV
          </button>
        </>
      }
      leftCards={
        <>
          <VerdictRail
              status={verdictStatus}
              statusLabel={verdictLabel}
              solverVersion="ApexSim 2.0"
              runId={run ? run.run_hash.slice(0, 12) : null}
              inputSha256={run?.run_hash ?? selectedVehicleEntry?.validation.run_hash ?? null}
              heroes={[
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
                { label: "Conservation Check", value: simResult?.conservation?.verdict ?? null },
              ]}
            />
          <StudioCard title="Test conditions" testId="apexsim-test-conditions">
            <dl className="space-y-1 text-xs">
              <div className="flex items-baseline justify-between gap-2">
                <dt className="text-gray-400">Vehicle</dt>
                <dd className="truncate font-mono text-gray-100">{selectedVehicleEntry?.label ?? "None"}</dd>
              </div>
              <div className="flex items-baseline justify-between gap-2">
                <dt className="text-gray-400">Reference circuit</dt>
                <dd className="truncate font-mono text-gray-100">{selectedTrack?.name ?? "None"}</dd>
              </div>
              <div className="flex items-baseline justify-between gap-2">
                <dt className="text-gray-400">Setup overrides</dt>
                <dd className="font-mono text-gray-100">{Object.keys(overrides).length}</dd>
              </div>
              <div className="flex items-baseline justify-between gap-2">
                <dt className="text-gray-400">Drive layout</dt>
                <dd className="truncate font-mono text-gray-100">
                  {driveLayoutLabel(activeManifest?.drive) ?? "Not stated"}
                </dd>
              </div>
              {aeroModelRangeRows(simResult?.aero_model_range).map((row) => (
                <div key={row.label} className="flex items-baseline justify-between gap-2">
                  <dt className="text-gray-400">{row.label}</dt>
                  <dd className="font-mono text-gray-100">{row.value}</dd>
                </div>
              ))}
            </dl>
          </StudioCard>
          <DriveLayoutNotice basis={simResult?.drive ?? null} />
        </>
      }
      numbersColumn={{
        rows: apexNumbersRows,
        allInputs: (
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
              driveLayout={driveLayout}
              driveSplit={driveSplit}
              onChangeDriveLayout={(next) => {
                setDriveLayout(next);
                setSimResult(null);
              }}
              onChangeDriveSplit={setDriveSplit}
              onSelectVehicle={handleSelectVehicle}
              onSelectTrack={handleSelectTrack}
              onChangeOverride={(k, v) => {
                setOverrideSource("studio setup adjustment");
                setOverrideOrigins((prev) => ({ ...prev, [k]: "user" }));
                setOverrides((prev) => ({ ...prev, [k]: v }));
              }}
              onApplyBatchOverrides={(batch, sourceLabel, origin) => {
                if (sourceLabel) setOverrideSource(sourceLabel);
                setOverrideOrigins((prev) => {
                  const next = { ...prev };
                  for (const key of Object.keys(batch)) next[key] = origin ?? "workspace";
                  return next;
                });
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
        ),
      }}
      footer={{
        provenance: { label: "Provenance & warnings", onClick: () => setProvenanceOpen(true) },
        build: "ApexSim 2.0",
        inputHash: run?.run_hash ?? null,
        runAt: lastRunAt,
        acceptance: simResult?.conservation?.verdict ?? null,
      }}
      inventory={APEXSIM_INVENTORY}
    >
      <div className="flex flex-col gap-3 p-3">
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
          warningsOpen={provenanceOpen}
          onWarningsOpenChange={setProvenanceOpen}
          hideWarningsTrigger
        />

        {quotaRefusal ? <QuotaNotice key={quotaRefusal.at} sentence={quotaRefusal.sentence} /> : null}
        {presetsError ? <ErrorCard error={presetsError} context="Loading ApexSim Presets" /> : null}
        {simError ? <ErrorCard error={simError} context="ApexSim Lap Simulation" /> : null}

        <div className="rounded border border-hairline bg-panel">
          <div className="space-y-3 p-2">
            {TABS.map((tab) => {
              const panelId = PANEL_FOR_TAB[tab.id];
              const onScreen = visibility.shown.includes(panelId);
              return (
                <section
                  key={tab.id}
                  id={`panel-${panelId}`}
                  data-testid={`apexsim-panel-${tab.id}`}
                  data-panel-state={onScreen ? "shown" : "hidden"}
                  className={panelClassName(visibility, panelId)}
                >
                  {panelBody(tab.id)}
                </section>
              );
            })}
          </div>
          <PanelChips
            panels={APEXSIM_PANELS}
            activeId={PANEL_FOR_TAB[activeTab]}
            pinned={layers.pinned}
            onShow={showPanel}
            onPin={layers.pin}
            variant="in-card"
          />
        </div>
      </div>
    </StudioCockpit>
  );
}

/** Tab id to panel id. One panel per workspace tab; the tab strip is the panel selector. */
const PANEL_FOR_TAB: Record<CenterTab, string> = {
  blueprint: "apexsim.panel.pitwall",
  ggv: "apexsim.panel.ggv",
  damperscope: "apexsim.panel.damperscope",
  compare: "apexsim.panel.compare",
  sensitivity: "apexsim.panel.sensitivity",
  telemetry: "apexsim.panel.telemetry",
};

const NOT_AVAILABLE = "Not available";

function fixed(value: number | null | undefined, decimals: number): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return NOT_AVAILABLE;
  return value.toFixed(decimals);
}

/** Cockpit value for a declared number id. Never shows 0 for a number that is not there. */
function cockpitNumberValue(
  id: string,
  run: NonNullable<SimulateResponse["run"]> | null,
  simResult: SimulateResponse | null,
): CockpitNumber | null {
  switch (id) {
    case "apexsim.number.lap_time":
      return { id, label: "Lap Time", value: fixed(run?.lap_time_s, 3), unit: "s" };
    case "apexsim.number.peak_lat_g":
      return { id, label: "Peak Lateral Accel", value: fixed(run?.peak_lat_g, 2), unit: "g" };
    case "apexsim.number.min_plank_clearance":
      return {
        id,
        label: "Min Plank Clearance",
        value: run ? fixed(run.min_ground_clearance_m * 1000, 2) : NOT_AVAILABLE,
        unit: "mm",
      };
    case "apexsim.number.min_bumpstop_margin":
      return {
        id,
        label: "Min Bumpstop Margin",
        value: run ? fixed(run.min_bumpstop_margin_m * 1000, 2) : NOT_AVAILABLE,
        unit: "mm",
      };
    case "apexsim.number.understeer_gradient":
      return {
        id,
        label: "Understeer Gradient",
        value: fixed(run?.understeer_gradient_deg_per_g, 2),
        unit: "deg/g",
      };
    case "apexsim.number.lltd_aero_balance":
      return {
        id,
        label: "LLTD Front / Aero Front",
        value: run
          ? `${(run.lltd_used * 100).toFixed(1)}% / ${(run.aero_balance_front * 100).toFixed(1)}%`
          : NOT_AVAILABLE,
      };
    case "apexsim.number.conservation_check":
      return {
        id,
        label: "Conservation Check",
        value: simResult?.conservation?.verdict ?? NOT_AVAILABLE,
      };
    default:
      return null;
  }
}
