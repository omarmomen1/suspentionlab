"use client";

import { useState, useCallback, useEffect, useRef, Suspense } from "react";
import { GitCompare, Sliders, CheckCircle, AlertCircle } from "lucide-react";
import Plot from "../../components/sim/Plot";
import SessionEndedNotice from "../../components/sim/SessionEndedNotice";
import { problemFromResponse, problemFromThrown, networkProblem, isNetworkFailure, isSessionProblem, isAccessProblem, type ApiProblem } from "../../lib/apiProblem";
import StudioShell from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import VerdictRail from "../../components/v2/VerdictRail";
import PanelChips from "../../components/studio/PanelChips";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { SETUP_SENS_INVENTORY, SETUP_SENS_PANELS } from "../../components/studio/inventories-setup-analysis";
import { CockpitNumber, panelClassName, panelVisibility } from "../../components/studio/viewMode";
import { useAuth } from "../../contexts/AuthContext";
import PlanGate from "../../components/PlanGate";
import { KN_PER_M } from "../../lib/units";
import SetupDiffViewer from "../../components/sim/SetupDiffViewer";
import { INK, LIME, MUTED, limeLayout } from "../../lib/chartTheme";
import { createAdoptedInputsGate, createDebouncedRunner, solveDebounceMs, type DebouncedRunner } from "../../lib/solveSchedule";
import { useWorkspace } from "../../contexts/WorkspaceContext";
import { verdictStatusFor } from "../../lib/runRefusal";

// ─── Types ───────────────────────────────────────────────────────────────────

interface SuspensionSetup {
  k_spring_front: number;   // N/m
  k_spring_rear:  number;   // N/m
  k_arb_front:    number;   // N/m
  k_arb_rear:     number;   // N/m
  ride_height_front: number; // mm
  ride_height_rear:  number; // mm
}

interface SensitivityResult {
  arb_balance: {
    baseline_arb_balance:        number;
    perturbed_arb_balance:       number;
    delta_lat_transfer_front_n:  number;
    delta_lat_transfer_rear_n:   number;
    understeer_tendency:         string;
  };
  ride_height_sensitivity: {
    delta_rh_front_mm:         number;
    delta_downforce_total_n:   number;
    delta_downforce_front_n:   number;
    delta_downforce_rear_n:    number;
    note:                      string;
  };
  suspension_info: {
    k_spring_front_nm:          number;
    k_spring_rear_nm:           number;
    k_arb_front_nm:             number;
    k_arb_rear_nm:              number;
    ride_height_front_mm:       number;
    ride_height_rear_mm:        number;
    roll_stiffness_front_nmrad: number;
    roll_stiffness_rear_nmrad:  number;
    roll_stiffness_total_nmrad: number;
    pitch_stiffness_nmrad:      number;
    arb_balance_fraction:       number;
    arb_only_share_front?:      number | null;
  };
  operating_point: {
    speed_ms:     number;
    speed_kmh:    number;
    lateral_g:    number;
    q_dynamic_pa: number;
  };
}

// ─── Helpers ─────────────────────────────────────────────────────────────────

const fmt = (v: number, d: number) => new Intl.NumberFormat("en-US", { maximumFractionDigits: d, minimumFractionDigits: d }).format(v);
const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

function Slider({
  label, unit, value, min, max, step = 100,
  onChange, fmt: fmtValue = (v: number) => v.toFixed(0),
}: {
  label: string; unit: string; value: number;
  min: number; max: number; step?: number;
  onChange: (v: number) => void;
  fmt?: (v: number) => string;
}) {
  const pct = ((value - min) / (max - min)) * 100;
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between">
        <span className="text-xs text-zinc-400">{label}</span>
        <span className="font-mono text-xs text-white">
          {fmtValue(value)} <span className="text-xs text-zinc-300">{unit}</span>
        </span>
      </div>
      <div className="relative h-1.5 rounded-full bg-[#1a1a1c]">
        <div
          className="absolute h-full rounded-full bg-gradient-to-r from-[#C8F04B]/60 to-[#C8F04B]"
          style={{ width: `${pct}%` }}
        />
        <input
          type="range" min={min} max={max} step={step} value={value} aria-label={label}
          onChange={e => onChange(Number(e.target.value))}
          className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
        />
      </div>
      <div className="flex justify-between text-xs text-zinc-300">
        {/* Bounds are formatted with the same formatter as the value above, so a
            control never states its range in a different unit from its reading. */}
        <span>{fmtValue(min)}</span>
        <span>{fmtValue(max)}</span>
      </div>
    </div>
  );
}

// ─── Main Page ────────────────────────────────────────────────────────────────

function SetupSensitivityContent() {
  const { fetchWithAuth } = useAuth();
  // The car this page solves is the workspace vehicle. It used to be a hard-coded
  // 800 kg / 2.70 m car while the status bar above named the workspace vehicle, so
  // every number on the page described a car the user never chose.
  const { vehicle: wsVehicle, setup: wsSetup } = useWorkspace();
  const [viewMode, setViewMode] = useState<"diff" | "sensitivity">("diff");
  const layers = useStudioLayers("setup-sensitivity");
  const [activePanel, setActivePanel] = useState(SETUP_SENS_PANELS[0].id);

  const [setup, setSetup] = useState<SuspensionSetup>({
    k_spring_front:    wsSetup.k_spring_front,
    k_spring_rear:     wsSetup.k_spring_rear,
    k_arb_front:       wsSetup.k_arb_front,
    k_arb_rear:        wsSetup.k_arb_rear,
    ride_height_front: wsSetup.ride_height_front_mm,
    ride_height_rear:  wsSetup.ride_height_rear_mm,
  });

  // Follow the workspace when a different setup is selected, so the sliders always
  // start from the setup the rest of the app is showing. Adopting that setup is not an
  // edit: it must not spend a trial run, so it is recorded as an adoption below.
  const adoptedInputs = useRef(createAdoptedInputsGate());
  useEffect(() => {
    adoptedInputs.current.adopt();
    setSetup({
      k_spring_front:    wsSetup.k_spring_front,
      k_spring_rear:     wsSetup.k_spring_rear,
      k_arb_front:       wsSetup.k_arb_front,
      k_arb_rear:        wsSetup.k_arb_rear,
      ride_height_front: wsSetup.ride_height_front_mm,
      ride_height_rear:  wsSetup.ride_height_rear_mm,
    });
  }, [wsSetup.id, wsSetup.k_spring_front, wsSetup.k_spring_rear, wsSetup.k_arb_front,
      wsSetup.k_arb_rear, wsSetup.ride_height_front_mm, wsSetup.ride_height_rear_mm]);

  // The vehicle block sent to /lapsim/sensitivity, built from the workspace vehicle.
  // The workspace records no longitudinal CG position, so the CG sits at mid-wheelbase;
  // it records no aero data either, so the aero block stays the class-typical one the
  // page has always used and the page says so.
  const vehicleBody = useCallback((s: SuspensionSetup) => ({
    mass_props: {
      total_mass:     wsVehicle.mass_kg,
      h_cog:          wsVehicle.cg_height_m,
      wheelbase:      wsVehicle.wheelbase_m,
      cog_dist_front: wsVehicle.wheelbase_m / 2,
      track_front:    wsVehicle.track_width_m,
      track_rear:     wsVehicle.track_width_m,
    },
    aero: { cl_base: 1.8, cd_base: 0.95, frontal_area: 1.70,
            cop_fraction: 0.45, cl_rh_sens: 0.02 },
    suspension: {
      k_spring_front:    s.k_spring_front,
      k_spring_rear:     s.k_spring_rear,
      k_arb_front:       s.k_arb_front,
      k_arb_rear:        s.k_arb_rear,
      ride_height_front: s.ride_height_front,
      ride_height_rear:  s.ride_height_rear,
    },
  }), [wsVehicle.mass_kg, wsVehicle.cg_height_m, wsVehicle.wheelbase_m, wsVehicle.track_width_m]);

  const [operatingPoint, setOperatingPoint] = useState({
    speed_ms:         50,
    lateral_g:        2.0,
    delta_arb_front:  5_000,
    delta_ride_height: 5,
  });

  const [result, setResult] = useState<SensitivityResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [ranAt, setRanAt] = useState<string | null>(null);

  const fetchSensitivity = useCallback(async (s: SuspensionSetup, op: typeof operatingPoint) => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchWithAuth("/api/v1/lapsim/sensitivity", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          speed_ms:          op.speed_ms,
          lateral_g:         op.lateral_g,
          delta_arb_front:   op.delta_arb_front,
          delta_ride_height: op.delta_ride_height,
          vehicle: vehicleBody(s),
        }),
      });
      if (!res.ok) {
        // The status, problem type and request_id are what tell a session problem
        // apart from a solver problem, so they are kept, not collapsed into a string.
        const body = await res.json().catch(() => null);
        setError(problemFromResponse(res, body, "Request failed"));
        return;
      }
      setResult(await res.json());
      setRanAt(new Date().toISOString().slice(0, 19).replace("T", " ") + " UTC");
    } catch (e: any) {
      setError(isNetworkFailure(e) ? networkProblem() : problemFromThrown(e, "Request failed"));
    } finally {
      setLoading(false);
    }
  }, [fetchWithAuth, vehicleBody]);

  // One run per settled input change, and none on mount or when the page adopts the
  // workspace setup. This page used to fetch as soon as it rendered and again every
  // 300 ms while a slider moved. "Run sensitivity" starts the first run, or the first
  // input change the user makes does.
  const latestInputs = useRef({ setup, operatingPoint, fetchSensitivity });
  latestInputs.current = { setup, operatingPoint, fetchSensitivity };
  const runnerRef = useRef<DebouncedRunner | null>(null);
  if (runnerRef.current === null) {
    runnerRef.current = createDebouncedRunner(() => {
      const latest = latestInputs.current;
      void latest.fetchSensitivity(latest.setup, latest.operatingPoint);
    }, solveDebounceMs("setup-sensitivity"));
  }
  useEffect(() => {
    if (!adoptedInputs.current.allowRun()) return;
    runnerRef.current?.schedule();
  }, [setup, operatingPoint]);
  useEffect(() => () => runnerRef.current?.cancel(), []);

  const runSensitivity = () => {
    runnerRef.current?.cancel();
    void fetchSensitivity(setup, operatingPoint);
  };

  // Update individual setup field
  const setS = (key: keyof SuspensionSetup) => (v: number) =>
    setSetup(prev => ({ ...prev, [key]: v }));

  const si = result?.suspension_info;
  const ab = result?.arb_balance;
  const rh = result?.ride_height_sensitivity;

  // ── Roll stiffness donut data: front lime, rear neutral ───────────────────
  const donutData: any[] = si
    ? [({
        type: "pie" as const,
        values: [si.roll_stiffness_front_nmrad, si.roll_stiffness_rear_nmrad],
        labels: ["Front", "Rear"],
        hole: 0.62,
        marker: { colors: [LIME, "#5b6270"] },
        textinfo: "none",
        hovertemplate: "%{label}: %{value:.0f} N·m/rad<extra></extra>",
      } as any)]
    : [];

  // ── Downforce sensitivity bar: one accent, sign carried by the labels ─────
  const dfData = rh
    ? [{
        type: "bar" as const,
        x: ["Total", "Front", "Rear"],
        y: [rh.delta_downforce_total_n, rh.delta_downforce_front_n, rh.delta_downforce_rear_n],
        marker: { color: [LIME, INK, MUTED] },
        text: [
          `${rh.delta_downforce_total_n > 0 ? "+" : ""}${rh.delta_downforce_total_n.toFixed(0)}N`,
          `${rh.delta_downforce_front_n > 0 ? "+" : ""}${rh.delta_downforce_front_n.toFixed(0)}N`,
          `${rh.delta_downforce_rear_n  > 0 ? "+" : ""}${rh.delta_downforce_rear_n.toFixed(0)}N`,
        ],
        textposition: "outside" as const,
        textfont: { color: "#888", size: 10 },
      }]
    : [];

  // One number on this page: the backend's. No client-side second implementation.
  const balance = si?.arb_balance_fraction ?? 0;
  const hasRun = Boolean(result && !error);

  const numbers: CockpitNumber[] = hasRun && si && ab && rh ? [
    { id: "setup-sensitivity.number.arb_balance", label: "Front share of roll stiffness, springs and ARB", value: fmt(balance * 100, 1), unit: "%" },
    ...(finite(si.roll_stiffness_total_nmrad) ? [{ id: "setup-sensitivity.number.roll_total", label: "Total roll stiffness", value: fmt(si.roll_stiffness_total_nmrad, 0), unit: "N m/rad" }] : []),
    ...(finite(rh.delta_downforce_total_n) ? [{ id: "setup-sensitivity.number.delta_df", label: `Downforce delta, RH ${operatingPoint.delta_ride_height} mm`, value: `${rh.delta_downforce_total_n > 0 ? "+" : ""}${fmt(rh.delta_downforce_total_n, 0)}`, unit: "N" }] : []),
    ...(finite(ab.delta_lat_transfer_front_n) ? [{ id: "setup-sensitivity.number.delta_lt", label: "Front load-transfer delta", value: `${ab.delta_lat_transfer_front_n > 0 ? "+" : ""}${fmt(ab.delta_lat_transfer_front_n, 0)}`, unit: "N" }] : []),
  ] : [];

  const rows = hasRun && si && rh && result ? [
    { label: "Front roll stiffness", value: fmt(si.roll_stiffness_front_nmrad, 0), unit: "N m/rad" },
    ...(finite(si.arb_only_share_front) ? [{ label: "ARB-only front share", value: fmt(si.arb_only_share_front * 100, 1), unit: "%" }] : []),
    { label: "Rear roll stiffness", value: fmt(si.roll_stiffness_rear_nmrad, 0), unit: "N m/rad" },
    { label: "Pitch stiffness", value: fmt(si.pitch_stiffness_nmrad, 0), unit: "N m/rad" },
    ...(finite(ab?.delta_lat_transfer_rear_n) ? [{ label: "Rear load-transfer delta", value: `${(ab!.delta_lat_transfer_rear_n > 0 ? "+" : "")}${fmt(ab!.delta_lat_transfer_rear_n, 0)}`, unit: "N" }] : []),
    ...(ab?.understeer_tendency ? [{ label: "Understeer tendency", value: ab.understeer_tendency === "more" ? "More understeer" : ab.understeer_tendency === "less" ? "Less understeer" : "Balanced" }] : []),
    // Wheel rate: dynamic_lap_sim.py forms the corner force as k_spring_front_nm * wheel deflection
    // and adds k_spring + k_arb in the same N/m before the track term, so this is a rate at the
    // wheel. The handling page's spring input is the same axis, named there as such.
    { label: "Front spring rate (at the wheel)", value: fmt(si.k_spring_front_nm / 1000, 1), unit: "kN/m" },
    { label: "Rear spring rate (at the wheel)", value: fmt(si.k_spring_rear_nm / 1000, 1), unit: "kN/m" },
    // Wheel rate: the backend builds roll stiffness as 0.5*k*track^2 + k_arb*track^2,
    // so this field is N/m, shown here in kN/m. Not the handling model's Nm/rad term.
    { label: "Front ARB rate", value: fmt(si.k_arb_front_nm / 1000, 1), unit: KN_PER_M },
    { label: "Rear ARB rate", value: fmt(si.k_arb_rear_nm / 1000, 1), unit: KN_PER_M },
    { label: "Front ride height", value: fmt(si.ride_height_front_mm, 0), unit: "mm" },
    { label: "Rear ride height", value: fmt(si.ride_height_rear_mm, 0), unit: "mm" },
    { label: "Speed at operating point", value: fmt(result.operating_point.speed_kmh, 0), unit: "km/h" },
    { label: "Lateral accel", value: fmt(result.operating_point.lateral_g, 1), unit: "g" },
    { label: "Dynamic pressure", value: fmt(result.operating_point.q_dynamic_pa, 0), unit: "Pa" },
  ] : [];

  const visibility = panelVisibility(layers.mode, SETUP_SENS_PANELS, layers.pinned, activePanel);
  const showPanel = (id: string) => {
    setActivePanel(id);
    if (layers.mode === "full" && typeof document !== "undefined") {
      document.getElementById(`panel-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  const plotCfg = { responsive: true, displayModeBar: false };

  return (
    <StudioShell
      pageId="setup-sensitivity"
      title="Setup sensitivity"
      subtitle="ARB balance, ride height and aero coupling, live from the lap model"
      methodLabel="Lap-model sensitivity"
      status={{ label: loading ? "Working" : error ? "Failed" : hasRun ? "Computed" : "Not run", tone: loading ? "idle" : error ? "bad" : hasRun ? "ok" : "idle" }}
      numbers={numbers}
      primaryAction={{
        label: "Run sensitivity",
        onClick: runSensitivity,
        loading,
        disabled: loading,
      }}
      secondaryActions={
        <div className="flex items-stretch rounded-xl border border-white/10 bg-white/5 p-1">
          <button
            onClick={() => setViewMode("diff")}
            className={`flex items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 font-mono text-xs font-bold transition-all ${
              viewMode === "diff" ? "bg-signal text-carbon shadow-md" : "text-gray-400 hover:text-white"
            }`}
          >
            <GitCompare size={13} />
            Setup Diff
          </button>
          <button
            onClick={() => setViewMode("sensitivity")}
            className={`flex items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 font-mono text-xs font-bold transition-all ${
              viewMode === "sensitivity" ? "bg-signal text-carbon shadow-md" : "text-gray-400 hover:text-white"
            }`}
          >
            <Sliders size={13} />
            Sensitivity Sliders
          </button>
        </div>
      }
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      leftCards={
        <>
          <VerdictRail
            status={loading && !result ? "RUNNING" : error ? verdictStatusFor(error) : hasRun ? "OK" : "NOT_RUN"}
            statusLabel={loading && !result ? "Working" : error ? "Failed" : hasRun ? "Computed" : "Not run"}
            heroes={[]}
            solverVersion="/lapsim/sensitivity"
          >
            <p data-testid="setup-sensitivity-scope-note" className="text-xs leading-relaxed text-gray-400">
              Linear sensitivity of roll balance and downforce around the current setup at one operating
              point. A ranking of which knob matters, not a lap-time statement. Simulation output only: no
              measured vehicle or rig data backs these numbers.
            </p>
            <p data-testid="setup-sensitivity-vehicle-note" className="mt-3 text-xs leading-relaxed text-gray-400">
              Solving {wsVehicle.name}: {fmt(wsVehicle.mass_kg, 0)} kg, {wsVehicle.wheelbase_m.toFixed(2)} m wheelbase,
              {" "}{wsVehicle.track_width_m.toFixed(2)} m track front and rear, CG {wsVehicle.cg_height_m.toFixed(2)} m high, its longitudinal position assumed at mid-wheelbase (the workspace vehicle records height only).
              Aero is class-typical (CL 1.8, 1.70 m2, 45% front, 0.02 per mm); the workspace vehicle carries no aero data.
            </p>
            {rh?.note && (
              <p className="mt-3 text-xs leading-relaxed text-gray-400" data-testid="setup-sensitivity-note">{rh.note}</p>
            )}
            {error && (isSessionProblem(error) || isAccessProblem(error)) && (
              <SessionEndedNotice problem={error} className="mt-3" />
            )}
            {error && !(isSessionProblem(error) || isAccessProblem(error)) && (
              <p role="alert" className="mt-3 text-xs leading-snug text-red-300">{error.message}</p>
            )}
          </VerdictRail>
          <StudioCard title="Test conditions" testId="setup-sensitivity-test-conditions">
            <dl className="space-y-1 text-xs">
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Vehicle</dt><dd className="text-right font-mono text-gray-100">{fmt(wsVehicle.mass_kg, 0)} kg / {wsVehicle.wheelbase_m.toFixed(2)} m</dd></div>
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Corner speed</dt><dd className="font-mono text-gray-100">{fmt(operatingPoint.speed_ms * 3.6, 0)} km/h</dd></div>
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Lateral accel</dt><dd className="font-mono text-gray-100">{fmt(operatingPoint.lateral_g, 1)} g</dd></div>
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">ARB perturbation</dt><dd className="font-mono text-gray-100">{fmt(operatingPoint.delta_arb_front / 1000, 1)} kN/m</dd></div>
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">RH perturbation</dt><dd className="font-mono text-gray-100">{fmt(operatingPoint.delta_ride_height, 0)} mm</dd></div>
            </dl>
          </StudioCard>
        </>
      }
      numbersColumn={hasRun ? { rows } : undefined}
      footer={{ build: "/lapsim/sensitivity", runAt: ranAt, acceptance: null }}
      inventory={SETUP_SENS_INVENTORY}
    >
      {viewMode === "diff" ? (
        <SetupDiffViewer activeSetup={setup} />
      ) : (
        <div className="space-y-4">
          <StudioCard title="Setup and operating point" testId="setup-sensitivity-inputs">
            <div className="grid grid-cols-1 gap-x-6 gap-y-4 md:grid-cols-2 xl:grid-cols-4">
              <div className="space-y-4">
                <p className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Spring rates (kN/m at the wheel)</p>
                <Slider label="Front spring (at the wheel)" unit="kN/m" value={setup.k_spring_front}
                  min={10_000} max={80_000} step={500} onChange={setS("k_spring_front")}
                  fmt={v => (v/1000).toFixed(1)} />
                <Slider label="Rear spring (at the wheel)" unit="kN/m" value={setup.k_spring_rear}
                  min={10_000} max={80_000} step={500} onChange={setS("k_spring_rear")}
                  fmt={v => (v/1000).toFixed(1)} />
              </div>
              <div className="space-y-4">
                <p className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Anti-roll bars (kN/m at the wheel)</p>
                <Slider label="Front ARB" unit="kN/m" value={setup.k_arb_front}
                  min={0} max={50_000} step={1_000} onChange={setS("k_arb_front")}
                  fmt={v => (v/1000).toFixed(1)} />
                <Slider label="Rear ARB" unit="kN/m" value={setup.k_arb_rear}
                  min={0} max={50_000} step={1_000} onChange={setS("k_arb_rear")}
                  fmt={v => (v/1000).toFixed(1)} />
              </div>
              <div className="space-y-4">
                <p className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Ride height</p>
                <Slider label="Front RH" unit="mm" value={setup.ride_height_front}
                  min={10} max={80} step={1} onChange={setS("ride_height_front")} />
                <Slider label="Rear RH" unit="mm" value={setup.ride_height_rear}
                  min={15} max={100} step={1} onChange={setS("ride_height_rear")} />
              </div>
              <div className="space-y-4">
                <p className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Operating point</p>
                <Slider label="Corner speed" unit="km/h"
                  value={operatingPoint.speed_ms * 3.6}
                  min={36} max={324} step={3.6}
                  onChange={v => setOperatingPoint(p => ({ ...p, speed_ms: v / 3.6 }))} />
                <Slider label="Lateral G" unit="g"
                  value={operatingPoint.lateral_g}
                  min={0.5} max={4.0} step={0.1}
                  onChange={v => setOperatingPoint(p => ({ ...p, lateral_g: v }))}
                  fmt={v => v.toFixed(1)} />
                <Slider label="ARB perturbation" unit="kN/m"
                  value={operatingPoint.delta_arb_front}
                  min={500} max={20_000} step={500}
                  onChange={v => setOperatingPoint(p => ({ ...p, delta_arb_front: v }))}
                  fmt={v => (v/1000).toFixed(1)} />
                <Slider label="RH perturbation" unit="mm"
                  value={operatingPoint.delta_ride_height}
                  min={1} max={20} step={1}
                  onChange={v => setOperatingPoint(p => ({ ...p, delta_ride_height: v }))} />
              </div>
            </div>
          </StudioCard>

          <StudioCard title="Results" bodyClassName="p-0">
            <div className="space-y-3 p-2">
              {!result && (
                <div className="flex h-40 items-center justify-center text-xs text-gray-400">
                  Move a slider; the analysis updates as you change the setup.
                </div>
              )}
              <section
                id="panel-setup-sensitivity.panel.arb"
                data-testid="setup-sensitivity-panel-arb"
                className={panelClassName(visibility, "setup-sensitivity.panel.arb")}
              >
                {result && (
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                    <div className="flex flex-col items-center justify-center gap-2 p-3">
                      <p className="self-start text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Front share of roll stiffness</p>
                      <div className="relative h-24 w-24">
                        <svg viewBox="0 0 100 100" className="h-full w-full -rotate-90">
                          <circle cx="50" cy="50" r="40" fill="none" stroke="#1a1a1c" strokeWidth="12" />
                          <circle cx="50" cy="50" r="40" fill="none"
                            stroke={LIME} strokeWidth="12"
                            strokeDasharray={`${balance * 251.2} 251.2`}
                            strokeLinecap="round" />
                        </svg>
                        <div className="absolute inset-0 flex flex-col items-center justify-center">
                          <span className="text-xl font-bold text-[#C8F04B]">{fmt(balance * 100, 1)}%</span>
                          <span className="text-xs text-zinc-300">front</span>
                        </div>
                      </div>
                      <div className="text-center text-xs leading-relaxed text-zinc-400">
                        <span className="text-[#C8F04B]">● </span> Front &nbsp;
                        <span className="text-gray-400">● </span> Rear
                      </div>
                      <div className="rounded-full bg-white/5 px-2 py-0.5 text-xs font-medium text-gray-200">
                        {balance > 0.52 ? "Understeer bias" : balance < 0.45 ? "Oversteer bias" : "Balanced"}
                      </div>
                      {finite(si?.arb_only_share_front) ? (
                        <p className="text-center text-xs text-zinc-400">Bars alone: {fmt((si!.arb_only_share_front as number) * 100, 1)}% front</p>
                      ) : null}
                    </div>
                    <div className="p-3">
                      <p className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Roll stiffness split</p>
                      {donutData.length > 0 ? (
                        <Plot
                          data={donutData}
                          layout={{
                            paper_bgcolor: "transparent", plot_bgcolor: "transparent",
                            font: { color: "#94A3B8", size: 11 },
                            height: 170, showlegend: true,
                            legend: { orientation: "h", y: -0.2, font: { color: "#888", size: 9 } },
                            margin: { l: 0, r: 0, t: 10, b: 30 },
                          }}
                          config={plotCfg}
                          style={{ width: "100%", height: 170 }}
                        />
                      ) : (
                        <div className="flex h-40 items-center justify-center text-xs text-zinc-300">Fetching…</div>
                      )}
                    </div>
                    <div className="flex flex-col justify-center gap-3 p-3">
                      <p className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">ARB perturbation effect</p>
                      {ab ? (
                        <>
                          <div className="space-y-2">
                            <div className="flex items-center justify-between">
                              <span className="text-xs text-gray-400">Front delta load transfer</span>
                              <span className="font-mono text-[13px] font-bold text-white">
                                {ab.delta_lat_transfer_front_n > 0 ? "+" : ""}
                                {ab.delta_lat_transfer_front_n.toFixed(0)}
                                <span className="ml-0.5 text-xs text-zinc-300">N</span>
                              </span>
                            </div>
                            <div className="flex items-center justify-between">
                              <span className="text-xs text-gray-400">Rear delta load transfer</span>
                              <span className="font-mono text-[13px] font-bold text-white">
                                {ab.delta_lat_transfer_rear_n > 0 ? "+" : ""}
                                {ab.delta_lat_transfer_rear_n.toFixed(0)}
                                <span className="ml-0.5 text-xs text-zinc-300">N</span>
                              </span>
                            </div>
                          </div>
                          <div className="rounded-lg border border-white/10 bg-white/5 px-2 py-1 text-center text-xs font-medium text-gray-200">
                            {ab.understeer_tendency === "more"
                              ? "More understeer"
                              : ab.understeer_tendency === "less"
                                ? "Less understeer"
                                : "Balanced response"}
                          </div>
                          <div className="text-xs text-gray-400">
                            Stiffening front ARB by{" "}
                            <span className="text-gray-200">{(operatingPoint.delta_arb_front/1000).toFixed(1)} kN/m</span>
                          </div>
                        </>
                      ) : (
                        <div className="text-xs text-gray-400">Fetching…</div>
                      )}
                    </div>
                  </div>
                )}
              </section>
              <section
                id="panel-setup-sensitivity.panel.transfer"
                data-testid="setup-sensitivity-panel-transfer"
                className={panelClassName(visibility, "setup-sensitivity.panel.transfer")}
              >
                {ab ? (
                  <Plot
                    data={[
                      {
                        type: "bar",
                        x: ["Baseline front LT", `With +${(operatingPoint.delta_arb_front/1000).toFixed(0)}k ARB`],
                        y: [
                          ab.baseline_arb_balance * 800 * operatingPoint.lateral_g * 9.81 * 0.30 / 1.55,
                          ab.perturbed_arb_balance * 800 * operatingPoint.lateral_g * 9.81 * 0.30 / 1.55,
                        ],
                        marker: { color: [LIME, INK] },
                        text: [
                          `${(ab.baseline_arb_balance * 100).toFixed(1)}% front`,
                          `${(ab.perturbed_arb_balance * 100).toFixed(1)}% front`,
                        ],
                        textposition: "outside" as const,
                        textfont: { color: "#888", size: 10 },
                      },
                    ]}
                    layout={limeLayout(
                      `Load transfer change, ARB +${(operatingPoint.delta_arb_front/1000).toFixed(1)} kN/m front`,
                      "",
                      "Front lateral load transfer (N)",
                      { showlegend: false },
                    )}
                    useResizeHandler style={{ width: "100%", height: 260 }} config={plotCfg}
                  />
                ) : (
                  <div className="flex h-40 items-center justify-center text-xs text-zinc-300">Fetching…</div>
                )}
              </section>
              <section
                id="panel-setup-sensitivity.panel.aero"
                data-testid="setup-sensitivity-panel-aero"
                className={panelClassName(visibility, "setup-sensitivity.panel.aero")}
              >
                {dfData.length > 0 ? (
                  <Plot
                    data={dfData}
                    layout={limeLayout(
                      `Aero delta, ride height ${operatingPoint.delta_ride_height > 0 ? "-" : "+"}${Math.abs(operatingPoint.delta_ride_height)} mm`,
                      "",
                      "Downforce delta (N)",
                      { showlegend: false },
                    )}
                    useResizeHandler style={{ width: "100%", height: 260 }} config={plotCfg}
                  />
                ) : (
                  <div className="flex h-40 items-center justify-center text-xs text-zinc-300">Fetching…</div>
                )}
              </section>
              <section
                id="panel-setup-sensitivity.panel.summary"
                data-testid="setup-sensitivity-panel-summary"
                className={panelClassName(visibility, "setup-sensitivity.panel.summary")}
              >
                {si && ab && rh && result ? (
                  <div className="p-2">
                    <dl className="grid grid-cols-1 gap-x-8 text-xs md:grid-cols-2">
                      {[
                        { label: "Front spring rate (at the wheel)", value: `${(si.k_spring_front_nm / 1000).toFixed(1)} kN/m` },
                        { label: "Rear spring rate (at the wheel)", value: `${(si.k_spring_rear_nm / 1000).toFixed(1)} kN/m` },
                        { label: "Front ARB rate", value: `${(si.k_arb_front_nm / 1000).toFixed(1)} ${KN_PER_M}` },
                        { label: "Rear ARB rate", value: `${(si.k_arb_rear_nm / 1000).toFixed(1)} ${KN_PER_M}` },
                        { label: "ARB balance (front)", value: `${(si.arb_balance_fraction * 100).toFixed(1)}%`, ok: si.arb_balance_fraction >= 0.44 && si.arb_balance_fraction <= 0.54 },
                        { label: "Front ride height", value: `${si.ride_height_front_mm.toFixed(0)} mm`, ok: si.ride_height_front_mm >= 15 },
                        { label: "Rear ride height", value: `${si.ride_height_rear_mm.toFixed(0)} mm`, ok: si.ride_height_rear_mm >= 25 },
                        { label: `Downforce delta (±${operatingPoint.delta_ride_height} mm RH)`, value: `${rh.delta_downforce_total_n > 0 ? "+" : ""}${rh.delta_downforce_total_n.toFixed(0)} N` },
                        { label: "Speed (operating point)", value: `${result.operating_point.speed_kmh.toFixed(0)} km/h` },
                        { label: "Dynamic pressure", value: `${result.operating_point.q_dynamic_pa.toFixed(0)} Pa` },
                      ].map(({ label, value, ok }) => (
                        <div key={label} className="flex items-center justify-between border-b border-[#1a1a1c] py-1.5 last:border-0">
                          <span className="text-xs text-zinc-400">{label}</span>
                          <div className="flex items-center gap-1.5">
                            {ok !== undefined && (
                              ok
                                ? <CheckCircle size={10} className="text-[#C8F04B]" />
                                : <AlertCircle size={10} className="text-red-500" />
                            )}
                            <span className="font-mono text-xs text-white">{value}</span>
                          </div>
                        </div>
                      ))}
                    </dl>
                  </div>
                ) : (
                  <div className="flex h-40 items-center justify-center text-xs text-zinc-300">Fetching…</div>
                )}
              </section>
            </div>
            <PanelChips
              panels={SETUP_SENS_PANELS}
              activeId={activePanel}
              pinned={layers.pinned}
              onShow={showPanel}
              onPin={layers.pin}
              variant="in-card"
            />
          </StudioCard>
        </div>
      )}
    </StudioShell>
  );
}

export default function SetupSensitivityPage() {
  return (
    <Suspense fallback={<div className="flex h-full items-center justify-center text-sm text-gray-400">Loading environment&hellip;</div>}>
      <PlanGate required="PRO" feature="Setup Sensitivity & ARB / Ride-Height Sweeps">
        <SetupSensitivityContent />
      </PlanGate>
    </Suspense>
  );
}
