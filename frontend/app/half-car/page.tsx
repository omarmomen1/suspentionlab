"use client";

import { HALF_CAR_BASIS, halfCarAxleLabel, HALF_CAR_BASIS_NOTE } from "../../lib/axleCornerLabels";
import { decideProfileLoad } from "../../lib/profileLoad";
import { useState, useEffect, useMemo, Suspense } from "react";
import { useSearchParams } from "next/navigation";
import Plot from "../../components/sim/Plot";
import SessionEndedNotice from "../../components/sim/SessionEndedNotice";
import { problemFromResponse, problemFromThrown, networkProblem, isNetworkFailure, asProblem, isSessionProblem, isAccessProblem } from "../../lib/apiProblem";
import StudioShell from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import VerdictRail from "../../components/v2/VerdictRail";
import PanelChips from "../../components/studio/PanelChips";
import ParamInput, { ParamGroup } from "../../components/studio/analysis/ParamInput";
import { SecondaryButton } from "../../components/studio/analysis/FormField";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { HALF_CAR_INVENTORY, HALF_CAR_PANELS } from "../../components/studio/inventories-setup-analysis";
import { CockpitNumber, panelClassName, panelVisibility } from "../../components/studio/viewMode";
import { useUndoRedo } from "../../hooks/useUndoRedo";
import { useJobPolling } from "../../hooks/useJobPolling";
import { promptModal } from "../../components/sim/ModalHost";
import PDFExport from "../../components/PDFExport";
import PlanGate from "../../components/PlanGate";
import { halfCarExportMetrics } from "../../lib/exportMetrics";
import { hopRows } from "../../lib/halfCarHop";
import { formatModesToast } from "../../lib/reportHonesty";
import DataExport from "../../components/DataExport";
import ComparePanel from "../../components/ComparePanel";
import SimHistory, { saveSimulationToHistory } from "../../components/SimHistory";
import DamperLUTInput from "../../components/DamperLUTInput";
import { useAuth } from "../../contexts/AuthContext";
import { apiFetch } from "../../lib/api";
import { formatApiError } from "../../lib/api_client";
import { computePsd } from "../../lib/fft";
import { GRID, INK, LIME, MUTED, limeLayout } from "../../lib/chartTheme";
import { SPRING_RATE_AXIS_TEXT } from "../../lib/springRateAxis";
import { verdictStatusFor } from "../../lib/runRefusal";

/** half_car.py has no motion ratio: the field is used as the axle spring rate at the wheel. */
export const halfCarSpringRateLabel = (axle: "Front" | "Rear") =>
  `${axle} Spring rate (${HALF_CAR_BASIS}, ${SPRING_RATE_AXIS_TEXT.wheel})`;

interface HalfCarResults {
  f_n_heave: number;
  f_n_pitch: number;
  /** Both hop modes, with the split the backend used: "front_rear" or "phase". */
  f_n_uf?: number;
  f_n_ur?: number;
  hop_label_split?: string;
  hop_modes?: { f_hz: number; character: string; front_share: number; rear_share: number }[];
  [key: string]: any;
}

type HalfCarState = HalfCarResults | { error: boolean; message: string; [key: string]: any };
type Toast = { msg: string; type: "success" | "error" };

const DEFAULT_PARAMS = {
  m_s: 1200.0, I_y: 1800.0, m_uf: 40.0, m_ur: 40.0, k_sf: 30000.0, k_sr: 35000.0, c_f: 2500.0, c_r: 3000.0,
  k_tf: 250000.0, k_tr: 250000.0, L: 2.6, weight_dist: 50.0, speed_kph: 72.0, road_profile: "step", amplitude: 0.05, frequency: 2.0, duration: 5.0,
  damper_curve_v_f: null as number[] | null, damper_curve_f_f: null as number[] | null,
  damper_curve_v_r: null as number[] | null, damper_curve_f_r: null as number[] | null,
};

const fmt = (v: number, d: number) => new Intl.NumberFormat("en-US", { maximumFractionDigits: d, minimumFractionDigits: d }).format(v);
const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

function HalfCarDashboard() {
  const searchParams = useSearchParams();
  const { authHeader, fetchWithAuth } = useAuth();
  const { pollJob } = useJobPolling();

  const [isRunning, setIsRunning] = useState(false);
  const [isSaving,  setIsSaving]  = useState(false);
  const [results,   setResults]   = useState<HalfCarState | null>(null);
  const [toast,     setToast]     = useState<Toast | null>(null);
  const [ranAt,     setRanAt]     = useState<string | null>(null);
  const layers = useStudioLayers("half-car");
  const [activePanel, setActivePanel] = useState(HALF_CAR_PANELS[0].id);

  const [params, setParams, { undo, redo, reset }] = useUndoRedo(DEFAULT_PARAMS);

  const showToast = (msg: string, type: Toast["type"]) => { setToast({ msg, type }); setTimeout(() => setToast(null), 3500); };

  useEffect(() => {
    const profileId = searchParams.get("load");
    if (!profileId) return;
    fetchWithAuth(`/api/v1/profiles/${profileId}`)
      .then((r) => { if (!r.ok) throw new Error(); return r.json(); })
      .then((data) => {
        // A setup saved for another model describes a different car here: the same
        // m_uf is one corner on /full-car and an axle total on this page.
        const verdict = decideProfileLoad("half-car", data);
        if (!verdict.load) {
          showToast(verdict.message, "error");
          return;
        }
        if (data.params) {
          setParams((prev: any) => ({ ...prev, ...data.params }));
          showToast(`Loaded "${data.name}" from Garage`, "success");
        }
      })
      .catch(() => showToast("Could not load profile", "error"));
  }, [searchParams]);

  const buildPayload = () => {
    const b = params.L * (params.weight_dist / 100.0);
    const a = params.L - b;
    return {
      params: { m_s: params.m_s, I_y: params.I_y, m_uf: params.m_uf, m_ur: params.m_ur, k_sf: params.k_sf, k_sr: params.k_sr, c_f: params.c_f, c_r: params.c_r, k_tf: params.k_tf, k_tr: params.k_tr, L: params.L, a: a, b: b, speed_mps: params.speed_kph / 3.6, c_tf: 0.0, c_tr: 0.0, damper_curve_v_f: params.damper_curve_v_f, damper_curve_f_f: params.damper_curve_f_f, damper_curve_v_r: params.damper_curve_v_r, damper_curve_f_r: params.damper_curve_f_r },
      profile: { profile_type: params.road_profile, amplitude: params.amplitude, frequency: params.frequency, duration: params.duration },
    };
  };

  const runSimulation = async () => {
    setIsRunning(true);
    setResults(null);
    try {
      const res = await fetchWithAuth("/api/v1/simulate/half-car", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildPayload()),
      });
      if (!res.ok) {
        // Keep the status, problem type and request_id: a 401 is an ended session, and
        // the page can only say so if the caller passes them through.
        const body = await res.json().catch(() => null);
        setResults({ error: true, ...problemFromResponse(res, body, "Simulation failed") });
        setIsRunning(false);
        return;
      }
      const data = await res.json();
      const stamp = () => setRanAt(new Date().toISOString().slice(0, 19).replace("T", " ") + " UTC");
      if (data.job_id) {
        pollJob({
          jobId: data.job_id,
          authHeader,
          onCompleted: (result) => {
            setResults(result);
            stamp();
            saveSimulationToHistory("sl_sim_history_hcar", params, result);
            setIsRunning(false);
          },
          onFailed: (msg) => {
            setResults({ error: true, message: msg });
            setIsRunning(false);
          },
        });
      } else {
        setResults(data);
        stamp();
        saveSimulationToHistory("sl_sim_history_hcar", params, data);
        setIsRunning(false);
      }
    } catch (err) {
      setResults({ error: true, ...(isNetworkFailure(err) ? networkProblem() : problemFromThrown(err, "Simulation failed")) });
      setIsRunning(false);
    }
  };

  const saveProfile = async () => {
    if (isSaving) return;
    const name = await promptModal("Name this Half Car setup:", "Custom 4-DOF Setup");
    if (!name) return;
    setIsSaving(true);
    try {
      const r = await apiFetch("/api/v1/profiles/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, vehicle_type: "HALF_CAR", params })
      });
      if (r.ok) {
        showToast("Setup saved to Garage!", "success");
      } else {
        const errBody = await r.json().catch(() => null);
        const msg = errBody?.detail ? String(errBody.detail) : formatApiError(errBody, `Failed to save (${r.status})`);
        showToast(msg, "error");
      }
    } catch (err) {
      showToast(formatApiError(err, "Failed to save profile"), "error");
    } finally {
      setIsSaving(false);
    }
  };

  // P0-PERF-01: O(N log N) FFT (lib/fft) replaces the O(N^2) DFT that froze
  // the UI thread on long simulations.
  const psdData = useMemo(() => {
    if (!results || results.error) return null;
    const ddz = results.ddz_s as number[];
    const t = results.time as number[];
    if (!ddz || ddz.length < 64) return null;
    const dt = t[1] - t[0], fs = 1 / dt;
    const { freqs, psd } = computePsd(ddz, fs);
    const psdOneSided = psd.map((v, k) => (k > 0 && k < psd.length - 1 ? 2 * v : v));
    return { freqs, psd: psdOneSided };
  }, [results]);

  const psdPitch = useMemo(() => {
    if (!results || results.error) return null;
    const ddtheta = results.ddtheta as number[];
    const t = results.time as number[];
    if (!ddtheta || ddtheta.length < 64) return null;
    const dt = t[1] - t[0], fs = 1 / dt;
    const { freqs, psd } = computePsd(ddtheta, fs);
    const psdOneSided = psd.map((v, k) => (k > 0 && k < psd.length - 1 ? 2 * v : v));
    return { freqs, psd: psdOneSided };
  }, [results]);

  const hasResults = Boolean(results && !results.error);
  const r = hasResults ? (results as HalfCarResults) : null;

  const numbers: CockpitNumber[] = r ? [
    ...(finite(r.f_n_heave) ? [{ id: "half-car.number.heave_freq", label: "Heave natural frequency", value: fmt(r.f_n_heave, 2), unit: "Hz" }] : []),
    ...(finite(r.f_n_pitch) ? [{ id: "half-car.number.pitch_freq", label: "Pitch natural frequency", value: fmt(r.f_n_pitch, 2), unit: "Hz" }] : []),
    ...(finite(r.rms_heave_accel) ? [{ id: "half-car.number.rms_heave", label: "RMS heave acceleration", value: fmt(r.rms_heave_accel, 3), unit: "m/s2" }] : []),
    ...(finite(r.rms_susp_travel_f) ? [{ id: "half-car.number.rms_travel_f", label: "RMS front suspension travel", value: fmt(r.rms_susp_travel_f * 1000, 1), unit: "mm" }] : []),
  ] : [];

  const rows = r ? [
    ...hopRows(r),
    ...(finite(r.rms_pitch_accel) ? [{ label: "RMS pitch acceleration", value: fmt(r.rms_pitch_accel, 3), unit: "rad/s2" }] : []),
    ...(finite(r.rms_susp_travel_r) ? [{ label: "RMS rear suspension travel", value: fmt(r.rms_susp_travel_r * 1000, 1), unit: "mm" }] : []),
    { label: "Road profile", value: params.road_profile },
    { label: "Speed", value: fmt(params.speed_kph, 0), unit: "km/h" },
    { label: "Sprung mass", value: fmt(params.m_s, 0), unit: "kg" },
    { label: "Wheelbase", value: fmt(params.L, 2), unit: "m" },
    { label: "Front weight bias", value: fmt(params.weight_dist, 0), unit: "%" },
    ...(params.damper_curve_v_f ? [{ label: "Front damper", value: "non-linear curve" }] : []),
    ...(params.damper_curve_v_r ? [{ label: "Rear damper", value: "non-linear curve" }] : []),
  ] : [];

  const visibility = panelVisibility(layers.mode, HALF_CAR_PANELS, layers.pinned, activePanel);
  const showPanel = (id: string) => {
    setActivePanel(id);
    if (layers.mode === "full" && typeof document !== "undefined") {
      document.getElementById(`panel-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  const plotCfg = { responsive: true, displayModeBar: false };
  const mm = (arr: number[] | undefined) => arr?.map((v) => v * 1000);
  const deg = (arr: number[] | undefined) => arr?.map((v) => v * 180 / Math.PI);

  return (
    <StudioShell
      pageId="half-car"
      title="Half car"
      subtitle="4-DOF pitch plane, heave and pitch coupling, RK45 ODE"
      methodLabel="4-DOF pitch plane"
      status={{ label: isRunning ? "Working" : results?.error ? "Failed" : r ? "Computed" : "Not run", tone: isRunning ? "idle" : results?.error ? "bad" : r ? "ok" : "idle" }}
      numbers={numbers}
      primaryAction={{ label: "Run solver", onClick: runSimulation, loading: isRunning }}
      secondaryActions={
        <>
          <SimHistory storageKey="sl_sim_history_hcar" renderParams={(p, m) => [["m_s", p.m_s], ["k_sf", p.k_sf], ["k_sr", p.k_sr], ["RMS", m?.rms_body_accel], ["TX", m?.peak_transmissibility], ["fₙ", m?.f_n_s]]} onRestore={(p) => { setParams(prev => ({ ...prev, ...p })); showToast("Restored from history", "success"); }} />
          <SecondaryButton onClick={saveProfile} disabled={isSaving}>Save setup</SecondaryButton>
          <PDFExport captureId="sim-report" fileName={`HCar_${params.m_s}`} metrics={halfCarExportMetrics(results)}
            disabled={isRunning}
            disabledReason="A solve is running. The export opens when it finishes." />
          <DataExport
            results={results}
            fileName={`HCar_${params.m_s}`}
            disabled={isRunning}
            disabledReason="A solve is running. The export opens when it finishes."
          />
        </>
      }
      onUndo={undo}
      onRedo={redo}
      onReset={reset}
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      leftCards={
        <>
          <VerdictRail
            status={isRunning ? "RUNNING" : results?.error ? verdictStatusFor(results.error) : r ? "OK" : "NOT_RUN"}
            statusLabel={isRunning ? "Working" : results?.error ? "Failed" : r ? "Computed" : "Not run"}
            heroes={[]}
            solverVersion="/simulate/half-car"
          >
            <p data-testid="half-car-scope-note" className="text-xs leading-relaxed text-gray-400">
              4-DOF pitch-plane model (heave, pitch, two wheel hops) with linear springs and optional
              non-linear damper curves, solved with RK45. Ride and body-control trends over the chosen
              road profile, not a lap-time statement. Simulation output only: no measured vehicle or rig
              data backs these numbers.
            </p>
            {results?.error && (isSessionProblem(asProblem(results)) || isAccessProblem(asProblem(results))) && (
              <SessionEndedNotice problem={results} className="mt-3" />
            )}
            {results?.error && !(isSessionProblem(asProblem(results)) || isAccessProblem(asProblem(results))) && (
              <p role="alert" className="mt-3 whitespace-pre-wrap text-xs leading-snug text-red-300">{results.message as string}</p>
            )}
          </VerdictRail>
          <StudioCard title="Test conditions" testId="half-car-test-conditions">
            <dl className="space-y-1 text-xs">
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Road profile</dt><dd className="font-mono text-gray-100">{params.road_profile}</dd></div>
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Amplitude</dt><dd className="font-mono text-gray-100">{fmt(params.amplitude * 1000, 0)} mm</dd></div>
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Duration</dt><dd className="font-mono text-gray-100">{fmt(params.duration, 1)} s</dd></div>
              {params.road_profile === "sine" && (
                <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Frequency</dt><dd className="font-mono text-gray-100">{fmt(params.frequency, 1)} Hz</dd></div>
              )}
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Speed</dt><dd className="font-mono text-gray-100">{fmt(params.speed_kph, 0)} km/h</dd></div>
            </dl>
          </StudioCard>
        </>
      }
      numbersColumn={{
        note: r ? undefined : "Not run yet. The numbers appear after a solve; the inputs below are live now.",
        rows,
        allInputs: (
          <div className="space-y-4" data-testid="half-car-all-inputs">
            <p className="text-xs text-zinc-400" data-testid="half-car-inputs-provenance">
              Assumed vehicle. These are generic half-car defaults (1200 kg, 1800 kg m2 pitch inertia, 30/35 kN/m
              springs), not measured from your car. Replace them with corner weights, a measured pitch inertia and
              damper rates before reading the frequencies or the RMS figures as yours. This page runs on its own axle
              defaults and has no vehicle library: the presets in the quarter-car library are per corner with a motion
              ratio, and this solver takes whole-car mass with axle-total rates, so they cannot describe this car.
            </p>
            <ParamGroup title="Sprung mass">
              <ParamInput id="hc-m-s" label="Total mass" unit="kg" step={10} value={params.m_s} onChange={(v) => setParams({ ...params, m_s: v })} />
              <ParamInput id="hc-i-y" label="Pitch inertia Iy" unit="kg m2" step={50} value={params.I_y} onChange={(v) => setParams({ ...params, I_y: v })} />
              <ParamInput id="hc-l" label="Wheelbase L" unit="m" step={0.1} value={params.L} onChange={(v) => setParams({ ...params, L: v })} />
              <ParamInput id="hc-wd" label="Weight dist (front)" unit="%" step={1} value={params.weight_dist} onChange={(v) => setParams({ ...params, weight_dist: v })} />
            </ParamGroup>
            <ParamGroup title="Front axle">
              <p className="text-xs text-gray-400" data-testid="half-car-basis-note">{HALF_CAR_BASIS_NOTE}</p>
              <ParamInput id="hc-m-uf" label={halfCarAxleLabel("Unsprung mass")} unit="kg" step={1} value={params.m_uf} onChange={(v) => setParams({ ...params, m_uf: v })} />
              <ParamInput id="hc-k-sf" label={halfCarSpringRateLabel("Front")} unit="N/m" step={500} value={params.k_sf} onChange={(v) => setParams({ ...params, k_sf: v })} />
              <ParamInput id="hc-c-f" label={halfCarAxleLabel("Damping")} unit="Ns/m" step={50} value={params.c_f} onChange={(v) => setParams({ ...params, c_f: v })} />
              <ParamInput id="hc-k-tf" label={halfCarAxleLabel("Tire stiffness")} unit="N/m" step={5000} value={params.k_tf} onChange={(v) => setParams({ ...params, k_tf: v })} />
              <DamperLUTInput label="Non-linear front damper" isActive={params.damper_curve_v_f !== null} onApply={(v, f) => setParams({ ...params, damper_curve_v_f: v, damper_curve_f_f: f })} onClear={() => setParams({ ...params, damper_curve_v_f: null, damper_curve_f_f: null })} />
            </ParamGroup>
            <ParamGroup title="Rear axle">
              <ParamInput id="hc-m-ur" label={halfCarAxleLabel("Unsprung mass")} unit="kg" step={1} value={params.m_ur} onChange={(v) => setParams({ ...params, m_ur: v })} />
              <ParamInput id="hc-k-sr" label={halfCarSpringRateLabel("Rear")} unit="N/m" step={500} value={params.k_sr} onChange={(v) => setParams({ ...params, k_sr: v })} />
              <ParamInput id="hc-c-r" label={halfCarAxleLabel("Damping")} unit="Ns/m" step={50} value={params.c_r} onChange={(v) => setParams({ ...params, c_r: v })} />
              <ParamInput id="hc-k-tr" label={halfCarAxleLabel("Tire stiffness")} unit="N/m" step={5000} value={params.k_tr} onChange={(v) => setParams({ ...params, k_tr: v })} />
              <DamperLUTInput label="Non-linear rear damper" isActive={params.damper_curve_v_r !== null} onApply={(v, f) => setParams({ ...params, damper_curve_v_r: v, damper_curve_f_r: f })} onClear={() => setParams({ ...params, damper_curve_v_r: null, damper_curve_f_r: null })} />
            </ParamGroup>
            <ParamGroup title="Road profile">
              <div className="flex items-center justify-between gap-2">
                <label htmlFor="half-car-road-profile" className="flex-1 text-xs text-gray-400">Profile type</label>
                <select id="half-car-road-profile" aria-label="Road profile type" value={params.road_profile} onChange={(e) => setParams({ ...params, road_profile: e.target.value })}
                  className="w-32 rounded border border-[#252525] bg-[#0d0d0d] px-2 py-1.5 text-xs text-white focus:border-[#C8F04B]/60 focus:outline-none">
                  <option value="step">Step</option>
                  <option value="sine">Sine Wave</option>
                  {/* canonical Wave 5A enum for the single half-sine bump */}
                  <option value="single_bump">Single Bump</option>
                  <option value="pothole">Pothole</option>
                  <option value="random">Random Rough</option>
                </select>
              </div>
              <ParamInput id="hc-amp" label="Amplitude" unit="m" step={0.005} value={params.amplitude} onChange={(v) => setParams({ ...params, amplitude: v })} />
              <ParamInput id="hc-dur" label="Duration" unit="s" step={0.5} value={params.duration} onChange={(v) => setParams({ ...params, duration: v })} />
              {params.road_profile === "sine" && (
                <ParamInput id="hc-freq" label="Frequency" unit="Hz" step={0.5} value={params.frequency} onChange={(v) => setParams({ ...params, frequency: v })} />
              )}
              <ParamInput id="hc-speed" label="Speed" unit="km/h" step={5} value={params.speed_kph} onChange={(v) => setParams({ ...params, speed_kph: v })} />
            </ParamGroup>
          </div>
        ),
      }}
      footer={{ build: "/simulate/half-car", runAt: ranAt, acceptance: null }}
      inventory={HALF_CAR_INVENTORY}
    >
      {toast && (
        <div role="alert" aria-live="polite" className={`fixed top-14 right-4 z-50 flex items-center gap-3 rounded-xl border px-4 py-3 text-sm font-medium shadow-2xl ${toast.type === "success" ? "border-[#C8F04B]/40 bg-[#C8F04B]/10 text-[#C8F04B]" : "border-red-500/40 bg-red-500/10 text-red-300"}`}>
          {toast.msg} <button onClick={() => setToast(null)} className="ml-1 opacity-50 hover:opacity-100">x</button>
        </div>
      )}
      {/* Screen Reader Live Solver Announcer */}
      <div className="sr-only" role="status" aria-live="polite">
        {isRunning
          ? "Solving 4-DOF half car ODE system..."
          : r
          ? formatModesToast(r, ["heave", "pitch"])
          : ""}
      </div>
      <StudioCard title="Results" bodyClassName="p-0">
        <div id="sim-report" className="space-y-3 p-2">
          {r && <ComparePanel current={r as unknown as React.ComponentProps<typeof ComparePanel>["current"]} />}
          {!r && !isRunning && (
            <div className="flex h-60 flex-col items-center justify-center gap-2 text-xs text-gray-400">
              <p>Configure the inputs and run the solver.</p>
              <p>4-DOF half car, RK45 ODE, pitch and heave coupling.</p>
            </div>
          )}
          <section
            id="panel-half-car.panel.time"
            data-testid="half-car-panel-time"
            className={panelClassName(visibility, "half-car.panel.time")}
          >
            {r && (
              <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                <Plot
                  data={[
                    { x: r.time, y: mm(r.z_s), type: "scatter", mode: "lines", name: "CG heave z_s", line: { color: LIME, width: 2 } },
                    { x: r.time, y: mm(r.z_uf), type: "scatter", mode: "lines", name: "Front z_uf", line: { color: INK, width: 1.5 } },
                    { x: r.time, y: mm(r.z_ur), type: "scatter", mode: "lines", name: "Rear z_ur", line: { color: MUTED, width: 1.5 } },
                    { x: r.time, y: mm(r.z_rf), type: "scatter", mode: "lines", name: "Road front", line: { color: "#555", width: 1, dash: "dash" } },
                    { x: r.time, y: mm(r.z_rr), type: "scatter", mode: "lines", name: "Road rear", line: { color: "#333", width: 1, dash: "dash" } },
                  ]}
                  layout={limeLayout("Vertical displacements", "Time (s)", "Displacement (mm)", {})}
                  useResizeHandler style={{ width: "100%", height: 320 }} config={plotCfg}
                />
                <Plot
                  data={[{ x: r.time, y: deg(r.theta), type: "scatter", mode: "lines", name: "Pitch angle", line: { color: LIME, width: 2 } }]}
                  layout={limeLayout("Pitch angle", "Time (s)", "Pitch (deg)", { showlegend: false })}
                  useResizeHandler style={{ width: "100%", height: 320 }} config={plotCfg}
                />
                <Plot
                  data={[{ x: r.time, y: r.ddz_s, type: "scatter", mode: "lines", name: "Heave accel", line: { color: LIME, width: 2 } }]}
                  layout={limeLayout("Heave acceleration", "Time (s)", "Acceleration (m/s2)", { showlegend: false })}
                  useResizeHandler style={{ width: "100%", height: 320 }} config={plotCfg}
                />
                <Plot
                  data={[{ x: r.time, y: r.ddtheta, type: "scatter", mode: "lines", name: "Pitch accel", line: { color: LIME, width: 2 } }]}
                  layout={limeLayout("Pitch acceleration", "Time (s)", "Acceleration (rad/s2)", { showlegend: false })}
                  useResizeHandler style={{ width: "100%", height: 320 }} config={plotCfg}
                />
              </div>
            )}
          </section>
          <section
            id="panel-half-car.panel.coupling"
            data-testid="half-car-panel-coupling"
            className={panelClassName(visibility, "half-car.panel.coupling")}
          >
            {r && (
              <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                <Plot
                  data={[{ x: mm(r.z_s), y: deg(r.theta), type: "scatter", mode: "lines", name: "Coupling", line: { color: LIME, width: 1.5 } }]}
                  layout={limeLayout("Heave vs pitch coupling", "Heave z_s (mm)", "Pitch (deg)", { showlegend: false })}
                  useResizeHandler style={{ width: "100%", height: 320 }} config={plotCfg}
                />
                <Plot
                  data={[
                    { x: r.time, y: mm(r.susp_travel_f), type: "scatter", mode: "lines", name: "Front travel", line: { color: LIME, width: 1.5 } },
                    { x: r.time, y: mm(r.susp_travel_r), type: "scatter", mode: "lines", name: "Rear travel", line: { color: INK, width: 1.5 } },
                  ]}
                  layout={limeLayout("Suspension travels", "Time (s)", "Travel (mm)", {})}
                  useResizeHandler style={{ width: "100%", height: 320 }} config={plotCfg}
                />
                <Plot
                  data={[
                    { x: r.time, y: r.tire_load_f, type: "scatter", mode: "lines", name: "Front tire delta Fz", line: { color: LIME, width: 1.5 } },
                    { x: r.time, y: r.tire_load_r, type: "scatter", mode: "lines", name: "Rear tire delta Fz", line: { color: INK, width: 1.5 } },
                  ]}
                  layout={limeLayout("Dynamic tire load variation", "Time (s)", "delta Fz (N)", {})}
                  useResizeHandler style={{ width: "100%", height: 320 }} config={plotCfg}
                />
                <div className="flex flex-col justify-center gap-4 p-5">
                  <p className="text-xs font-bold uppercase tracking-widest text-zinc-300">Pitch center geometry</p>
                  <div className="space-y-3 font-mono text-xs">
                    <div className="flex items-center justify-between border-b border-[#1a1a1a] pb-2"><span className="text-zinc-300">Static pitch center</span><span className="text-[#C8F04B]">Analytic</span></div>
                    <div className="flex items-center justify-between border-b border-[#1a1a1a] pb-2"><span className="text-zinc-300">Wheelbase (L)</span><span className="text-white">{params.L} m</span></div>
                    <div className="flex items-center justify-between border-b border-[#1a1a1a] pb-2"><span className="text-zinc-300">Front weight bias</span><span className="text-[#C8F04B]">{params.weight_dist}%</span></div>
                    <div className="flex items-center justify-between border-b border-[#1a1a1a] pb-2"><span className="text-zinc-300">Olcott bounce ratio</span><span className="text-gray-400">{((params.k_sf * (params.L - params.L * params.weight_dist / 100.0) ** 2) / (params.k_sr * (params.L * params.weight_dist / 100.0) ** 2)).toFixed(2)}</span></div>
                  </div>
                </div>
              </div>
            )}
          </section>
          <section
            id="panel-half-car.panel.phase"
            data-testid="half-car-panel-phase"
            className={panelClassName(visibility, "half-car.panel.phase")}
          >
            {r && (
              <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                <Plot
                  data={[{ x: mm(r.z_s), y: mm(r.dz_s), type: "scatter", mode: "lines", name: "Heave phase", line: { color: LIME, width: 1.5 } }]}
                  layout={limeLayout("Heave phase portrait", "z_s (mm)", "dz_s (mm/s)", { showlegend: false })}
                  useResizeHandler style={{ width: "100%", height: 320 }} config={plotCfg}
                />
                <Plot
                  data={[{ x: deg(r.theta), y: deg(r.dtheta), type: "scatter", mode: "lines", name: "Pitch phase", line: { color: LIME, width: 1.5 } }]}
                  layout={limeLayout("Pitch phase portrait", "theta (deg)", "dtheta (deg/s)", { showlegend: false })}
                  useResizeHandler style={{ width: "100%", height: 320 }} config={plotCfg}
                />
                <Plot
                  data={[{ x: mm(r.z_uf), y: mm(r.z_ur), type: "scatter", mode: "lines", name: "Wheel tracking", line: { color: LIME, width: 1.5 } }]}
                  layout={limeLayout("Front vs rear wheel tracking", "Front z_uf (mm)", "Rear z_ur (mm)", { showlegend: false })}
                  useResizeHandler style={{ width: "100%", height: 320 }} config={plotCfg}
                />
                <div className="flex flex-col justify-center gap-4 p-5">
                  <p className="text-xs font-bold uppercase tracking-widest text-zinc-300">State-space eigenvalues</p>
                  <div className="space-y-3 font-mono text-xs">
                    <div className="flex items-center justify-between border-b border-[#1a1a1a] pb-2"><span className="text-zinc-300">Heave mode</span><span className="text-[#C8F04B]">{r.f_n_heave.toFixed(2)} Hz</span></div>
                    <div className="flex items-center justify-between border-b border-[#1a1a1a] pb-2"><span className="text-zinc-300">Pitch mode</span><span className="text-[#C8F04B]">{r.f_n_pitch.toFixed(2)} Hz</span></div>
                    {hopRows(r, { short: true }).map((row) => (
                      <div key={row.label} className="flex items-center justify-between border-b border-[#1a1a1a] pb-2"><span className="text-zinc-300">{row.label}</span><span className="text-white">{row.value} {row.unit}</span></div>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </section>
          <section
            id="panel-half-car.panel.psd"
            data-testid="half-car-panel-psd"
            className={panelClassName(visibility, "half-car.panel.psd")}
          >
            {r && psdData && psdPitch ? (
              <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                <Plot
                  data={[{ x: psdData.freqs, y: psdData.psd, type: "scatter", mode: "lines", name: "PSD heave", line: { color: LIME, width: 2 } }]}
                  layout={limeLayout("PSD, heave acceleration", "Frequency (Hz)", "PSD ((m/s2)2/Hz)", {
                    showlegend: false,
                    xaxis: { title: { text: "Frequency (Hz)" }, type: "log", range: [Math.log10(0.1), Math.log10(50)], gridcolor: GRID },
                    yaxis: { title: { text: "PSD ((m/s2)2/Hz)" }, type: "log", gridcolor: GRID },
                  })}
                  useResizeHandler style={{ width: "100%", height: 320 }} config={plotCfg}
                />
                <Plot
                  data={[{ x: psdPitch.freqs, y: psdPitch.psd, type: "scatter", mode: "lines", name: "PSD pitch", line: { color: LIME, width: 2 } }]}
                  layout={limeLayout("PSD, pitch acceleration", "Frequency (Hz)", "PSD ((rad/s2)2/Hz)", {
                    showlegend: false,
                    xaxis: { title: { text: "Frequency (Hz)" }, type: "log", range: [Math.log10(0.1), Math.log10(50)], gridcolor: GRID },
                    yaxis: { title: { text: "PSD ((rad/s2)2/Hz)" }, type: "log", gridcolor: GRID },
                  })}
                  useResizeHandler style={{ width: "100%", height: 320 }} config={plotCfg}
                />
              </div>
            ) : r ? (
              <div className="flex h-40 items-center justify-center text-xs text-gray-400">
                The run is too short for a PSD (needs at least 64 samples).
              </div>
            ) : null}
          </section>
        </div>
        <PanelChips
          panels={HALF_CAR_PANELS}
          activeId={activePanel}
          pinned={layers.pinned}
          onShow={showPanel}
          onPin={layers.pin}
          variant="in-card"
        />
      </StudioCard>
    </StudioShell>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<div className="flex h-full items-center justify-center text-sm text-gray-400">Loading environment&hellip;</div>}>
      <PlanGate required="PRO" feature="Half-Car Pitch & Heave Solver">
        <HalfCarDashboard />
      </PlanGate>
    </Suspense>
  );
}
