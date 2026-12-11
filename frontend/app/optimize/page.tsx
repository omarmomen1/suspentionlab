"use client";

import React, { useState, useEffect, useMemo, Suspense } from "react";
import { useRouter } from "next/navigation";
import { useWorkspace } from "../../contexts/WorkspaceContext";
import Link from "next/link";
import { Zap } from "lucide-react";
import PlanGate from "../../components/PlanGate";
import { ExperimentApi, ParetoFrontierResponse, ParetoCandidate } from "../../lib/api_client";
import StudioShell from "../../components/studio/StudioShell";
import PanelChips from "../../components/studio/PanelChips";
import StudioCard from "../../components/studio/StudioCard";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { cockpitNumberIds, panelClassName, panelVisibility } from "../../components/studio/viewMode";
import type { CockpitNumber } from "../../components/studio/StudioShell";
import VerdictRail from "../../components/v2/VerdictRail";
import { BTN, BTN_PRIMARY, Callout, DataTable, Group, INPUT, KV, LinkButton, PanelFrame, Tag } from "../../components/workflow/parts";
import { summarizeCornerWarnings } from "../../lib/cornerWarnings";
import { batchRunPolicy, browserStorage, loadLastRun, optimizeRunKey, saveLastRun } from "../../lib/batchRunControl";
import { describeBaseParamsProvenance, optimizeBaseParams } from "../../lib/optimizeBaseParams";
import { useBatchRunControl } from "../../lib/useBatchRunControl";
import { OPTIMIZE_INVENTORY, OPTIMIZE_NUMBERS, OPTIMIZE_PANELS } from "./inventory";
import { SPRING_RATE_AXIS_TEXT } from "../../lib/springRateAxis";

/**
 * The optimiser derives the wheel rate as k_s * MR^2 (lib/optimizeBaseParams.ts:38-39), so the
 * number is a rate at the spring seat. The KPI keeps its own name: it is the best compromise,
 * not just any spring rate, so it takes the axis words and supplies the name itself.
 */
export const OPTIMIZE_SPRING_RATE_LABEL = `Best compromise spring rate (${SPRING_RATE_AXIS_TEXT.seat})`;

const isOptimal = (c: ParetoCandidate) => c.pareto_rank === 0 || c.is_pareto_optimal;
const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

function OptimizeContent() {
  const router = useRouter();
  const { vehicle } = useWorkspace();

  // Wave 16 item 1: this is a grid sweep (itertools.product over ksSteps x cSteps),
  // ranked by Pareto dominance. It is not NSGA-II and must not be called that.
  // Parameter grid ranges (wide feasible space for the grid-search Pareto sweep)
  const [ksMin, setKsMin] = useState<number>(15000);
  const [ksMax, setKsMax] = useState<number>(55000);
  const [ksSteps, setKsSteps] = useState<number>(6);

  const [cMin, setCMin] = useState<number>(900);
  const [cMax, setCMax] = useState<number>(3900);
  const [cSteps, setCSteps] = useState<number>(6);

  const [roadSpeed, setRoadSpeed] = useState<number>(30); // m/s (~108 km/h)
  // ISO 8608 road class the sweep is optimised on. B is the service's own default, so leaving this
  // alone changes nothing; picking a class sends it and the panel reports the class that came back.
  const [isoClass, setIsoClass] = useState<string>("B");

  // Optimization state
  const [isRunning, setIsRunning] = useState<boolean>(false);
  const [currentStep, setCurrentStep] = useState<number>(0);
  const [frontierData, setFrontierData] = useState<ParetoFrontierResponse | null>(null);
  const [selectedCandidate, setSelectedCandidate] = useState<ParetoCandidate | null>(null);
  const [filterMode, setFilterMode] = useState<"all" | "pareto" | "feasible">("pareto");
  const [hoveredCandidate, setHoveredCandidate] = useState<ParetoCandidate | null>(null);
  const [lastOptimizedAt, setLastOptimizedAt] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // A sweep is the most expensive request the app makes: one click can spend a
  // day of the deployment's CPU allowance. It only runs when asked, and the guard
  // refuses a second start while one is in flight or inside the cooldown after it.
  const batchRun = useBatchRunControl(batchRunPolicy.optimize.cooldownMs);
  const cooldownSeconds = Math.ceil(batchRun.cooldownRemainingMs / 1000);

  const runBatchOptimization = async (userTriggered = false) => {
    // Wave 16 item 2: no selected vehicle, no run. No hardcoded car.
    if (!vehicle) {
      setError("Select a vehicle in the workspace first - the sweep has to optimize your car, not a default.");
      return;
    }
    if (!batchRun.tryStart()) {
      // A second click while the sweep is running, or during its cooldown, does nothing.
      return;
    }
    setIsRunning(true);
    setError(null);
    // Wave 16 item 4: progress reflects the request, not a timer.
    setCurrentStep(1); // submitted

    let failed = false;
    try {
      setCurrentStep(2); // awaiting the solver
      const res = await ExperimentApi.batchOptimize({
        base_params: optimizeBaseParams(vehicle as any),
        param_ranges: {
          k_s: [ksMin, ksMax, ksSteps],
          c: [cMin, cMax, cSteps],
        },
        road_profile: {
          speed_mps: roadSpeed,
          iso_class: isoClass,
        },
      });

      setFrontierData(res);
      setLastOptimizedAt(new Date().toLocaleTimeString());
      // Remembered so a navigation back to this page still shows the last sweep.
      if (vehicle) {
        saveLastRun(optimizeRunKey(vehicle.id), res, browserStorage());
      }
      if (res.best_compromise) {
        setSelectedCandidate(res.best_compromise);
      } else if (res.candidates && res.candidates.length > 0) {
        setSelectedCandidate(res.candidates[0]);
      }
      if (userTriggered) {
        setTimeout(() => {
          document.getElementById("pareto-results")?.scrollIntoView({ behavior: "smooth" });
        }, 300);
      }
    } catch (err: any) {
      failed = true;
      setError(err?.message || "Failed to execute Pareto batch optimization.");
    } finally {
      setIsRunning(false);
      setCurrentStep(0);
      // A failed sweep leaves no cooldown, so Retry works straight away.
      batchRun.finish(failed ? "failed" : "completed");
    }
  };

  // Nothing runs on mount any more. Opening the page used to start a sweep of the
  // selected car (and before that, of a hardcoded one), which spent a full batch
  // of solves before the user asked for anything.
  //
  // Instead the last sweep for this vehicle is restored, so the page still shows
  // numbers after a navigation. The key is per vehicle, so one car's sweep never
  // appears against another.
  useEffect(() => {
    setFrontierData(null);
    setSelectedCandidate(null);
    setLastOptimizedAt(null);
    setError(null);
    if (!vehicle) return;
    const stored = loadLastRun<ParetoFrontierResponse>(optimizeRunKey(vehicle.id), browserStorage());
    if (!stored) return;
    setFrontierData(stored.value);
    setLastOptimizedAt(new Date(stored.savedAt).toLocaleTimeString());
    const best = stored.value.best_compromise ?? stored.value.candidates?.[0] ?? null;
    if (best) setSelectedCandidate(best);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [vehicle?.id]);

  // Filtered candidate list
  const displayedCandidates = useMemo(() => {
    if (!frontierData?.candidates) return [];
    if (filterMode === "pareto") {
      return frontierData.candidates.filter((c) => c.pareto_rank === 0 || c.is_pareto_optimal);
    }
    if (filterMode === "feasible") {
      return frontierData.candidates.filter((c) => c.feasible);
    }
    return frontierData.candidates;
  }, [frontierData, filterMode]);

  // Archetype setups: ensure distinct setups on multi-point Pareto frontiers
  const archetypeBestCompromise = frontierData?.best_compromise;
  const archetypeMaxGrip = useMemo(() => {
    const front = frontierData?.pareto_frontier;
    if (!front || front.length === 0) return null;
    const sorted = [...front].sort(
      (a, b) => (a.objectives.tire_load_variation || 0) - (b.objectives.tire_load_variation || 0)
    );
    return sorted.find((c) => front.length < 3 || c.candidate_id !== archetypeBestCompromise?.candidate_id) ?? sorted[0];
  }, [frontierData, archetypeBestCompromise]);

  const archetypeMaxComfort = useMemo(() => {
    const front = frontierData?.pareto_frontier;
    if (!front || front.length === 0) return null;
    const sorted = [...front].sort(
      (a, b) => (a.objectives.rms_body_accel || 0) - (b.objectives.rms_body_accel || 0)
    );
    return sorted.find(
      (c) =>
        front.length < 3 ||
        (c.candidate_id !== archetypeBestCompromise?.candidate_id && c.candidate_id !== archetypeMaxGrip?.candidate_id)
    ) ?? sorted[0];
  }, [frontierData, archetypeBestCompromise, archetypeMaxGrip]);

  const handleTestCandidate = (candidate: ParetoCandidate) => {
    const params = new URLSearchParams();
    params.set("clone_from", candidate.candidate_id);
    params.set("optimization_id", "opt-pareto-batch");
    if (candidate.params.k_s) params.set("k_s", candidate.params.k_s.toString());
    if (candidate.params.c) params.set("c", candidate.params.c.toString());
    router.push(`/experiment?${params.toString()}`);
  };

  const layers = useStudioLayers("optimize");
  const [activePanel, setActivePanel] = useState<string>("optimize.panel.frontier");
  const visibility = panelVisibility(layers.mode, OPTIMIZE_PANELS, layers.pinned, activePanel);
  const showPanel = (panelId: string) => {
    setActivePanel(panelId);
    if (layers.mode === "full" && typeof document !== "undefined") {
      document.getElementById(`panel-${panelId}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  const best = archetypeBestCompromise ?? null;
  const cockpitValue = (id: string): CockpitNumber | null => {
    if (!frontierData) return null;
    switch (id) {
      case "optimize.number.best_rms":
        return best && finite(best.objectives.rms_body_accel)
          ? { id, label: "Best compromise ride RMS", value: best.objectives.rms_body_accel.toFixed(2), unit: "m/s²" }
          : null;
      case "optimize.number.best_tire_var":
        return best && finite(best.objectives.tire_load_variation)
          ? { id, label: "Best compromise tire load var", value: best.objectives.tire_load_variation.toFixed(0), unit: "N" }
          : null;
      case "optimize.number.pareto_count":
        return { id, label: "Pareto-optimal designs", value: String(frontierData.pareto_optimal_count), tone: "plain" };
      case "optimize.number.feasible_count":
        return { id, label: "Feasible designs", value: String(frontierData.feasible_count), tone: "plain" };
      case "optimize.number.best_ks":
        return best && finite(best.params.k_s) ? { id, label: OPTIMIZE_SPRING_RATE_LABEL, value: best.params.k_s.toLocaleString("en-US"), unit: "N/m" } : null;
      case "optimize.number.best_c":
        return best && finite(best.params.c) ? { id, label: "Best compromise damping", value: best.params.c.toLocaleString("en-US"), unit: "Ns/m" } : null;
      case "optimize.number.evaluated":
        return { id, label: "Setups evaluated", value: String(frontierData.total_evaluated), tone: "plain" };
      default:
        return null;
    }
  };
  const cockpitNumbers = cockpitNumberIds(OPTIMIZE_NUMBERS, layers.pinned)
    .map(cockpitValue)
    .filter((n): n is CockpitNumber => Boolean(n));

  const gridSize = ksSteps * cSteps;
  const sweepLabel = isRunning
    ? "Evaluating candidates..."
    : cooldownSeconds > 0
      ? `Run again in ${cooldownSeconds}s`
      : `Run grid-search sweep (${gridSize} points)`;
  const fallbackWarnings: string[] = ((frontierData as any)?.fallback_warnings as string[] | undefined) ?? [];
  // Which sprung mass went to the solver, and the subtraction that produced it. Reads the
  // same breakdown the request is built from, so the page cannot state a figure it did not send.
  const massNote = describeBaseParamsProvenance(vehicle as any);
  // The optimizer flags every Pareto-optimal point that pins a parameter bound. Those
  // points are corner solutions: the search box ended before the real optimum did.
  const cornerWarnings: string[] = ((frontierData as any)?.corner_warnings as string[] | undefined) ?? [];
  const cornerSummary = summarizeCornerWarnings(cornerWarnings, 3);
  const cornerWarningsShown = cornerSummary.shown;

  const candCols = [
    { key: "id", header: "Candidate", render: (c: ParetoCandidate) => c.candidate_id },
    { key: "ks", header: "k_s", align: "right" as const, render: (c: ParetoCandidate) => `${c.params.k_s} N/m` },
    { key: "c", header: "c", align: "right" as const, render: (c: ParetoCandidate) => `${c.params.c} Ns/m` },
    { key: "rms", header: "Ride RMS", align: "right" as const, render: (c: ParetoCandidate) => (finite(c.objectives.rms_body_accel) ? `${c.objectives.rms_body_accel.toFixed(2)} m/s²` : "") },
    { key: "tv", header: "Tire load var", align: "right" as const, render: (c: ParetoCandidate) => (finite(c.objectives.tire_load_variation) ? `${c.objectives.tire_load_variation.toFixed(0)} N` : "") },
    { key: "tr", header: "Travel", align: "right" as const, render: (c: ParetoCandidate) => (finite(c.constraints.peak_susp_travel) ? `${c.constraints.peak_susp_travel.toFixed(1)} mm` : "") },
    { key: "rk", header: "Rank", align: "right" as const, render: (c: ParetoCandidate) => c.pareto_rank },
    {
      key: "cl",
      header: "Class",
      render: (c: ParetoCandidate) => (frontierData?.best_compromise?.candidate_id === c.candidate_id ? "Best compromise" : isOptimal(c) ? "Pareto optimal" : "Dominated"),
    },
    {
      key: "act",
      header: "",
      align: "right" as const,
      render: (c: ParetoCandidate) => (
        <button
          type="button"
          data-testid="btn-test-candidate-table"
          onClick={(e) => {
            e.stopPropagation();
            handleTestCandidate(c);
          }}
          className={BTN}
        >
          <Zap size={11} /> Test
        </button>
      ),
    },
  ];

  const archetype = (title: string, tag: string, cand: ParetoCandidate | null | undefined, text: string | undefined, foot: string | null) => (
    <div className="flex flex-col justify-between rounded border border-hairline bg-panel p-3" key={title}>
      <div>
        <div className="mb-1.5 flex flex-wrap items-center justify-between gap-1">
          <span className="text-xs font-semibold uppercase tracking-wide text-signal">{title}</span>
          <span className="text-xs text-gray-500">{tag}</span>
        </div>
        {cand ? (
          <>
            <div className="text-sm font-semibold text-white">{cand.candidate_id}</div>
            <div className="mb-1.5 font-mono text-xs text-gray-300">
              k_s {cand.params.k_s} N/m · c {cand.params.c} Ns/m
            </div>
            {text ? <p className="text-xs leading-relaxed text-gray-400">{text}</p> : null}
          </>
        ) : (
          <div className="text-xs text-gray-400">No setup found.</div>
        )}
      </div>
      {cand ? (
        <div className="mt-3 flex items-center justify-between gap-2 border-t border-hairline pt-2">
          <span className="text-xs text-gray-500">{foot}</span>
          <button type="button" onClick={() => handleTestCandidate(cand)} className={BTN}>
            <Zap size={11} /> Test this change
          </button>
        </div>
      ) : null}
    </div>
  );

  const frame = (panelId: string, testId: string, title: string, body: React.ReactNode) => (
    <section
      key={panelId}
      id={`panel-${panelId}`}
      data-testid={testId}
      data-panel-state={visibility.shown.includes(panelId) ? "shown" : "hidden"}
      className={panelClassName(visibility, panelId)}
    >
      <PanelFrame title={title} pinned={layers.pinned.includes(panelId)}>
        {body}
      </PanelFrame>
    </section>
  );

  return (
    <StudioShell
      pageId="optimize"
      title="Multi-Objective Pareto Optimization"
      subtitle="Ride comfort (RMS accel) against tire grip (load variation)"
      methodLabel="Grid-search sweep"
      status={frontierData ? { label: `${frontierData.total_evaluated} evaluated`, tone: "ok" } : { label: isRunning ? "Running" : "Not run", tone: "idle" }}
      numbers={cockpitNumbers}
      primaryAction={{ label: sweepLabel, onClick: () => runBatchOptimization(true), loading: isRunning }}
      secondaryActions={
        <>
          <LinkButton href="/">Command Center</LinkButton>
          <LinkButton href="/experiment">Hypothesis Testing</LinkButton>
          <span className="text-xs text-gray-500" data-testid="optimize-vehicle">
            {vehicle ? `Vehicle: ${vehicle.name ?? vehicle.id}` : "No vehicle selected. Pick one in the workspace."}
          </span>
        </>
      }
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      inventory={OPTIMIZE_INVENTORY}
      leftCards={
        <>
          <VerdictRail
            status={frontierData ? "COMPLETED" : "NOT_RUN"}
            statusLabel={frontierData ? "Sweep complete" : isRunning ? "Running" : "Not run"}
            solverVersion={frontierData?.solver ?? null}
            heroes={[
              ...(frontierData ? [{ label: "Validation state", value: frontierData.validation_state }] : []),
              ...(best ? [{ label: "Best compromise", value: best.candidate_id }] : []),
            ]}
          />
          <StudioCard title="Test conditions" testId="optimize-test-conditions">
            <KV
              rows={[
                { label: "Vehicle", value: vehicle ? String(vehicle.name ?? vehicle.id) : "None" },
                { label: "Vehicle speed", value: `${(roadSpeed * 3.6).toFixed(0)} km/h` },
                {
                  label: "Road class",
                  value: frontierData?.road_profile?.iso_class
                    ? `ISO 8608 class ${frontierData.road_profile.iso_class}`
                    : `ISO 8608 class ${isoClass} (not run)`,
                },
                { label: "Grid", value: `${ksSteps} x ${cSteps} = ${gridSize}` },
                { label: "Objective 1", value: "Min ride RMS accel", mono: false },
                { label: "Objective 2", value: "Min tire load var", mono: false },
              ]}
            />
          </StudioCard>
          {frontierData ? (
            <p className="text-xs text-gray-300" data-testid="road-class-used">
              Optimising on ISO 8608 class {frontierData.road_profile?.iso_class ?? isoClass} road at{" "}
              {((frontierData.road_profile?.speed_mps ?? roadSpeed) * 3.6).toFixed(0)} km/h.
              {frontierData.road_profile?.iso_class
                ? null
                : " The response did not state a road class, so this is the class that was sent."}
            </p>
          ) : null}
          {cornerWarnings.length > 0 ? (
            <Callout title="Pareto-optimal points sit on the edge of the swept range" testId="corner-warnings">
              <p className="mb-1">
                A Pareto-optimal point sitting on a parameter bound means the true optimum is probably outside the
                range you swept. The recommendation below describes this grid, not the car.
              </p>
              <ul className="space-y-1">
                {cornerWarningsShown.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
              {cornerSummary.remaining > 0 ? (
                <p className="mt-1 text-xs text-gray-400">
                  {cornerSummary.remaining} more Pareto-optimal {cornerSummary.remaining === 1 ? "point pins" : "points pin"} a different bound than the lines above. Widen
                  the range and run the sweep again before using any of them.
                </p>
              ) : null}
            </Callout>
          ) : null}
          {frontierData?.candidates_truncated && frontierData.candidates_note ? (
            <Callout title="The candidate list is truncated" testId="candidates-truncated">
              <p>{frontierData.candidates_note}</p>
            </Callout>
          ) : null}
          {fallbackWarnings.length > 0 || massNote ? (
            <Callout title="Vehicle parameter provenance and fallbacks" testId="fallback-warnings">
              <ul className="space-y-1">
                {massNote ? <li data-testid="corner-mass-note">{massNote}</li> : null}
                {fallbackWarnings.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            </Callout>
          ) : null}
          <StudioCard title="Other optimizers" testId="optimize-other-optimizers">
            <p className="mb-1 text-xs text-gray-400">API endpoints, not wired into this page yet.</p>
            <ul className="space-y-1 font-mono text-xs text-gray-300">
              <li>POST /api/v1/intelligence/pareto</li>
              <li>POST /api/v1/intelligence/constrained</li>
              <li>POST /api/v1/optimize</li>
            </ul>
          </StudioCard>
        </>
      }
      numbersColumn={{
        rows: [
          { label: "Spring rate range", value: `${ksMin.toLocaleString("en-US")} to ${ksMax.toLocaleString("en-US")}`, unit: "N/m" },
          { label: "Spring samples", value: String(ksSteps) },
          { label: "Damping range", value: `${cMin.toLocaleString("en-US")} to ${cMax.toLocaleString("en-US")}`, unit: "Ns/m" },
          { label: "Damping samples", value: String(cSteps) },
          { label: "Vehicle speed", value: (roadSpeed * 3.6).toFixed(0), unit: "km/h" },
          { label: "Grid size", value: String(gridSize), unit: "setups" },
        ],
        allInputs: (
          <div className="space-y-2 text-xs" data-testid="optimize-inputs">
            <div className="grid grid-cols-2 gap-2">
              <label className="block text-gray-400">
                Spring min (N/m)
                <input type="number" value={ksMin} step={2000} onChange={(e) => setKsMin(Number(e.target.value))} className={INPUT} />
              </label>
              <label className="block text-gray-400">
                Spring max (N/m)
                <input type="number" value={ksMax} step={2000} onChange={(e) => setKsMax(Number(e.target.value))} className={INPUT} />
              </label>
              <label className="block text-gray-400">
                Damping min (Ns/m)
                <input type="number" value={cMin} step={200} onChange={(e) => setCMin(Number(e.target.value))} className={INPUT} />
              </label>
              <label className="block text-gray-400">
                Damping max (Ns/m)
                <input type="number" value={cMax} step={200} onChange={(e) => setCMax(Number(e.target.value))} className={INPUT} />
              </label>
            </div>
            <label className="block text-gray-400">
              Vehicle speed: <span className="font-mono text-gray-100">{(roadSpeed * 3.6).toFixed(0)} km/h</span>
              <input type="range" min={15} max={60} value={roadSpeed} onChange={(e) => setRoadSpeed(Number(e.target.value))} className="mt-1 w-full accent-signal" />
            </label>
            <label className="block text-gray-400">
              Road class (ISO 8608)
              <select
                id="optimize-iso-class"
                value={isoClass}
                onChange={(e) => setIsoClass(e.target.value)}
                className="mt-1 w-full rounded border border-white/10 bg-black/30 px-2 py-1 font-mono text-gray-100"
              >
                {["A", "B", "C", "D"].map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </label>
            <button
              id="run-batch-optimize-btn"
              type="button"
              onClick={() => runBatchOptimization(true)}
              disabled={isRunning || cooldownSeconds > 0}
              className={`${BTN_PRIMARY} w-full`}
            >
              {sweepLabel}
            </button>
            <p className="text-xs text-gray-500">
              One sweep evaluates {gridSize} setups on the solver. It runs when you ask, and it waits {batchRunPolicy.optimize.cooldownMs / 1000}s after a run before another can start.
            </p>
          </div>
        ),
      }}
      footer={{
        build: frontierData?.solver ?? "Grid-search Pareto sweep",
        runAt: lastOptimizedAt,
        acceptance: null,
      }}
    >
      <div className="flex flex-col gap-3">
        {error ? (
          <Callout tone="bad" title="Optimization failed" role="alert" testId="optimize-error">
            <div className="flex items-start justify-between gap-3">
              <span>{error}</span>
              <button type="button" onClick={() => runBatchOptimization(true)} className={BTN}>
                Retry
              </button>
            </div>
          </Callout>
        ) : null}
        {isRunning ? (
          <div data-testid="optimize-progress">
            <Callout title="Sweep running">
              Waiting for the solver on {gridSize} candidates. The backend does not stream per-stage progress, so none is shown.
            </Callout>
          </div>
        ) : null}

        <div className="rounded border border-hairline bg-panel">
          <div className="space-y-3 p-2">
            {frame(
              "optimize.panel.frontier",
              "optimize-panel-frontier",
              "Pareto frontier: ride comfort vs grip consistency",
              frontierData ? (
                <div className="grid gap-3 xl:grid-cols-[minmax(0,1fr)_260px]">
                  <div className="min-w-0">
                    <ParetoScatter
                      candidates={frontierData.candidates}
                      frontier={frontierData.pareto_frontier}
                      selectedId={selectedCandidate?.candidate_id ?? null}
                      hovered={hoveredCandidate}
                      onSelect={setSelectedCandidate}
                      onHover={setHoveredCandidate}
                    />
                  </div>
                  <Group title="Candidate inspector" aside={selectedCandidate ? <span className="font-mono text-xs text-signal">{selectedCandidate.candidate_id}</span> : null}>
                    {selectedCandidate ? (
                      <div className="space-y-3">
                        <Tag tone={isOptimal(selectedCandidate) ? "lime" : "plain"}>
                          {isOptimal(selectedCandidate) ? "Pareto optimal (rank 0)" : `Dominated (rank ${selectedCandidate.pareto_rank})`}
                        </Tag>
                        <KV
                          rows={[
                            { label: "Spring k_s", value: `${selectedCandidate.params.k_s} N/m` },
                            { label: "Damping c", value: `${selectedCandidate.params.c} Ns/m` },
                            ...(finite(selectedCandidate.objectives.rms_body_accel) ? [{ label: "Ride RMS", value: `${selectedCandidate.objectives.rms_body_accel.toFixed(2)} m/s²` }] : []),
                            ...(finite(selectedCandidate.objectives.tire_load_variation) ? [{ label: "Tire load var", value: `${selectedCandidate.objectives.tire_load_variation.toFixed(0)} N` }] : []),
                            ...(finite(selectedCandidate.constraints.peak_susp_travel) ? [{ label: "Peak travel", value: `${selectedCandidate.constraints.peak_susp_travel.toFixed(1)} mm` }] : []),
                          ]}
                        />
                        {selectedCandidate.explanation ? <p className="text-xs leading-relaxed text-gray-400">{selectedCandidate.explanation}</p> : null}
                        <p className="text-xs text-gray-500">Unvalidated: a numerical simulation needs damper dyno sign-off.</p>
                        <button type="button" data-testid="btn-test-candidate-inspector" onClick={() => handleTestCandidate(selectedCandidate)} className={`${BTN_PRIMARY} w-full`}>
                          <Zap size={12} /> Test this candidate in the builder
                        </button>
                      </div>
                    ) : (
                      <p className="text-xs text-gray-400">Click any point on the plot to inspect its tradeoffs.</p>
                    )}
                  </Group>
                </div>
              ) : (
                <p className="text-xs text-gray-400">{vehicle ? "Run the sweep to plot the frontier." : "Select a vehicle in the workspace, then run the sweep."}</p>
              ),
            )}

            {frame(
              "optimize.panel.archetypes",
              "optimize-panel-archetypes",
              "Archetype setups",
              frontierData ? (
                <div className="grid gap-3 md:grid-cols-3">
                  {archetype("Best compromise", "closest to the utopia point", archetypeBestCompromise, frontierData.best_compromise_explanation, "Pareto rank 0")}
                  {archetype(
                    "Maximum grip",
                    "min dynamic load variation",
                    archetypeMaxGrip,
                    "Minimises normal load oscillation over kerbs and bumps, at the cost of more chassis heave excitation.",
                    archetypeMaxGrip && finite(archetypeMaxGrip.objectives.tire_load_variation) ? `Tire var ${archetypeMaxGrip.objectives.tire_load_variation.toFixed(0)} N` : null,
                  )}
                  {archetype(
                    "Maximum comfort",
                    "min heave RMS accel",
                    archetypeMaxComfort,
                    "Maximises bump isolation. Pitch and roll gradients rise under transient braking.",
                    archetypeMaxComfort && finite(archetypeMaxComfort.objectives.rms_body_accel) ? `Ride RMS ${archetypeMaxComfort.objectives.rms_body_accel.toFixed(2)} m/s²` : null,
                  )}
                </div>
              ) : (
                <p className="text-xs text-gray-400">Archetype setups appear after a sweep.</p>
              ),
            )}

            {frame(
              "optimize.panel.ranking",
              "optimize-panel-ranking",
              "Evaluated candidate ranking",
              frontierData ? (
                <div className="space-y-2">
                  <div className="flex flex-wrap gap-1.5" role="group" aria-label="Ranking filter">
                    {(
                      [
                        ["pareto", `Pareto optimal (${frontierData.pareto_optimal_count})`],
                        ["feasible", `All feasible (${frontierData.feasible_count})`],
                        ["all", `All grid (${frontierData.total_evaluated})`],
                      ] as const
                    ).map(([mode, label]) => (
                      <button
                        key={mode}
                        type="button"
                        aria-pressed={filterMode === mode}
                        onClick={() => setFilterMode(mode)}
                        className={`rounded border px-2.5 py-1 text-xs ${filterMode === mode ? "border-signal bg-signal text-carbon font-bold" : "border-hairline text-gray-300 hover:text-white"}`}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                  <DataTable testId="optimize-ranking-table" columns={candCols} rows={displayedCandidates} rowKey={(c) => c.candidate_id} selectedKey={selectedCandidate?.candidate_id ?? null} onRowClick={setSelectedCandidate} />
                </div>
              ) : (
                <p className="text-xs text-gray-400">The ranking table appears after a sweep.</p>
              ),
            )}
          </div>
          <PanelChips panels={OPTIMIZE_PANELS} activeId={activePanel} pinned={layers.pinned} onShow={showPanel} onPin={layers.pin} variant="in-card" />
        </div>
      </div>
    </StudioShell>
  );
}

/** Scatter of every evaluated candidate. Points without both objectives are left out, not defaulted. */
function ParetoScatter({
  candidates,
  frontier,
  selectedId,
  hovered,
  onSelect,
  onHover,
}: {
  candidates: ParetoCandidate[];
  frontier: ParetoCandidate[];
  selectedId: string | null;
  hovered: ParetoCandidate | null;
  onSelect: (c: ParetoCandidate) => void;
  onHover: (c: ParetoCandidate | null) => void;
}) {
  const pts = candidates.filter((c) => finite(c.objectives.rms_body_accel) && finite(c.objectives.tire_load_variation));
  if (pts.length === 0) return <p className="text-xs text-gray-400">No candidate has both objectives.</p>;
  const xs = pts.map((c) => c.objectives.rms_body_accel);
  const ys = pts.map((c) => c.objectives.tire_load_variation);
  const minX = Math.min(...xs) * 0.95;
  const maxX = Math.max(...xs) * 1.05;
  const minY = Math.min(...ys) * 0.95;
  const maxY = Math.max(...ys) * 1.05;
  const W = 600;
  const H = 340;
  const L = 52;
  const R = 12;
  const T = 12;
  const B = 44;
  const px = (v: number) => L + ((v - minX) / (maxX - minX || 1)) * (W - L - R);
  const py = (v: number) => H - B - ((v - minY) / (maxY - minY || 1)) * (H - T - B);
  const line = frontier
    .filter((c) => finite(c.objectives.rms_body_accel) && finite(c.objectives.tire_load_variation))
    .map((c) => ({ x: px(c.objectives.rms_body_accel), y: py(c.objectives.tire_load_variation) }))
    .sort((a, b) => a.x - b.x);
  return (
    <div className="relative" data-testid="optimize-scatter">
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full select-none" role="img" aria-label="Pareto frontier scatter plot">
        <rect x={L} y={T} width={W - L - R} height={H - T - B} fill="none" stroke="rgba(255,255,255,0.10)" />
        {[0.25, 0.5, 0.75].map((f) => (
          <g key={f}>
            <line x1={L} x2={W - R} y1={T + f * (H - T - B)} y2={T + f * (H - T - B)} stroke="rgba(255,255,255,0.05)" />
            <line y1={T} y2={H - B} x1={L + f * (W - L - R)} x2={L + f * (W - L - R)} stroke="rgba(255,255,255,0.05)" />
          </g>
        ))}
        {line.length > 1 ? <path d={line.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(" ")} fill="none" stroke="var(--color-signal)" strokeWidth="1.5" strokeDasharray="4 3" /> : null}
        {pts.map((c) => {
          const opt = isOptimal(c);
          const sel = selectedId === c.candidate_id;
          const cx = px(c.objectives.rms_body_accel);
          const cy = py(c.objectives.tire_load_variation);
          return (
            <g key={c.candidate_id} className="cursor-pointer" onClick={() => onSelect(c)} onMouseEnter={() => onHover(c)} onMouseLeave={() => onHover(null)}>
              {sel ? <circle cx={cx} cy={cy} r="12" fill="none" stroke="var(--color-white)" strokeWidth="1.5" /> : null}
              <circle cx={cx} cy={cy} r={opt ? 6 : 4} fill={opt ? "var(--color-signal)" : "var(--color-neutral-500)"} stroke={opt ? "var(--color-neutral-950)" : "var(--color-neutral-700)"} strokeWidth="1" />
            </g>
          );
        })}
        <text x={L} y={H - 8} fontSize="10" fill="var(--color-neutral-400)">Ride RMS accel (m/s²), lower is more comfortable. {minX.toFixed(2)} to {maxX.toFixed(2)}</text>
        <text x={L - 6} y={T + 8} fontSize="10" fill="var(--color-neutral-400)" textAnchor="end">{maxY.toFixed(0)}</text>
        <text x={L - 6} y={H - B} fontSize="10" fill="var(--color-neutral-400)" textAnchor="end">{minY.toFixed(0)}</text>
        <text x={L + 4} y={T + 12} fontSize="10" fill="var(--color-neutral-400)">Tire load var (N)</text>
      </svg>
      <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-gray-400">
        <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-signal" />Pareto optimal</span>
        <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-gray-500" />Dominated</span>
        {hovered ? (
          <span className="font-mono text-gray-200">
            {hovered.candidate_id}: k_s {hovered.params.k_s}, c {hovered.params.c}, RMS {hovered.objectives.rms_body_accel?.toFixed(2)}, var {hovered.objectives.tire_load_variation?.toFixed(0)}
          </span>
        ) : null}
      </div>
    </div>
  );
}

export default function OptimizePage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-black p-8 text-white">Loading Pareto optimization...</div>}>
      <PlanGate required="PRO" feature="Multi-Objective Pareto Setup Optimizer">
        <OptimizeContent />
      </PlanGate>
    </Suspense>
  );
}
