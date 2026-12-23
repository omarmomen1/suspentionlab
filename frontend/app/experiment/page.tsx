"use client";

import React, { useState, useEffect, Suspense } from "react";
import { useSearchParams } from "next/navigation";
import PlanGate from "../../components/PlanGate";
import { ArrowRight, ArrowUpRight, Play, RotateCcw, Zap } from "lucide-react";
import StudioShell from "../../components/studio/StudioShell";
import PanelChips from "../../components/studio/PanelChips";
import StudioCard from "../../components/studio/StudioCard";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { panelClassName, panelVisibility } from "../../components/studio/viewMode";
import type { CockpitNumber } from "../../components/studio/StudioShell";
import VerdictRail from "../../components/v2/VerdictRail";
import { BTN, BTN_PRIMARY, Callout, Group, INPUT, KV, LinkButton, PanelFrame, ParamSlider, Tag } from "../../components/workflow/parts";
import { EXPERIMENT_INVENTORY, EXPERIMENT_NUMBERS, EXPERIMENT_PANELS } from "./inventory";
import { ExperimentApi, ExperimentRecordResponse, MetricDeltaEntry } from "../../lib/api_client";
import { describeExperimentError } from "./errorMessage";
import { springRateLabel } from "../../lib/springRateAxis";

/** The experiment service derives the wheel rate as k_s * MR^2 (services/experiment_service.py:133). */
export const EXPERIMENT_SPRING_RATE_LABEL = springRateLabel("seat");

interface PresetQuestion {
  id: string;
  title: string;
  param: string;
  deltaPct: number;
}

const PRESET_QUESTIONS: PresetQuestion[] = [
  { id: "q1", title: "What happens if I increase front spring rate (k_s) by 10%?", param: "k_s", deltaPct: 10.0 },
  { id: "q2", title: "What happens if I reduce damping (c) by 15%?", param: "c", deltaPct: -15.0 },
  { id: "q3", title: "What happens if I soften the spring by 8%?", param: "k_s", deltaPct: -8.0 },
];

/**
 * The parameters this page can change. Defaults are the model baseline the backend
 * publishes (DEFAULT_BASELINE_PARAMS); they are shown as the baseline, never as results.
 */
const PARAM_PRESETS = [
  { key: "k_s", label: EXPERIMENT_SPRING_RATE_LABEL, unit: "N/m", defaultVal: 35000, step: 1000, min: 15000, max: 80000 },
  { key: "c", label: "Damping coefficient (c)", unit: "Ns/m", defaultVal: 2200, step: 100, min: 800, max: 6000 },
  { key: "k_arb_f", label: "Front anti-roll bar", unit: "N/m", defaultVal: 16000, step: 1000, min: 5000, max: 40000 },
  { key: "m_s", label: "Sprung mass (m_s)", unit: "kg", defaultVal: 320, step: 5, min: 200, max: 600 },
  { key: "k_t", label: "Tire vertical stiffness", unit: "N/m", defaultVal: 220000, step: 5000, min: 120000, max: 350000 },
  { key: "ride_height_mm", label: "Front ride height", unit: "mm", defaultVal: 35, step: 1, min: 20, max: 70 },
];

const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
/** A unit the run reports as "-" is dimensionless, so it is left off rather than printed as a dash. */
const unitText = (u?: string): string => (u && u.trim() !== "-" && u.trim() !== "" ? u : "");
const num = (v: unknown, digits = 2, unit = ""): string | null =>
  finite(v) ? `${v.toFixed(digits)}${unit ? ` ${unit}` : ""}` : null;

function ExperimentContent() {
  const searchParams = useSearchParams();
  const cloneFromParam = searchParams.get("clone_from");
  const optIdParam = searchParams.get("optimization_id");
  const ksParam = searchParams.get("k_s");
  const cParam = searchParams.get("c");

  const [question, setQuestion] = useState("What happens if I increase front spring rate (k_s) by 10%?");
  const [selectedParamKey, setSelectedParamKey] = useState("k_s");
  const [deltaMode, setDeltaMode] = useState<"pct" | "absolute">("pct");
  const [deltaPct, setDeltaPct] = useState(10.0);
  const [absoluteVal, setAbsoluteVal] = useState(38500);

  const [clonedCandidate, setClonedCandidate] = useState<{ id: string; optimizationId?: string; k_s?: number; c?: number } | null>(null);
  const [paramError, setParamError] = useState<string | null>(null);

  const [isExecuting, setIsExecuting] = useState(false);
  const [stage, setStage] = useState<"IDLE" | "SUBMITTED" | "SOLVING" | "COMPLETE" | "FAILED">("IDLE");
  const [result, setResult] = useState<ExperimentRecordResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [errorRef, setErrorRef] = useState<string | null>(null);
  const [ranAt, setRanAt] = useState<string | null>(null);

  // A cloned candidate only fills the parameter it actually carries, and only when the
  // value is inside the physical range this page accepts. Nothing is defaulted in.
  useEffect(() => {
    if (!cloneFromParam && !ksParam && !cParam) return;
    const parsedKs = ksParam !== null ? Number.parseFloat(ksParam) : undefined;
    const parsedC = cParam !== null ? Number.parseFloat(cParam) : undefined;
    if (parsedKs !== undefined && (!Number.isFinite(parsedKs) || parsedKs < 1000 || parsedKs > 500000)) {
      setParamError(`Candidate ${cloneFromParam ?? "unknown"} carries k_s = ${ksParam}, outside the 1,000 to 500,000 N/m range this page accepts.`);
      return;
    }
    if (parsedC !== undefined && (!Number.isFinite(parsedC) || parsedC < 100 || parsedC > 50000)) {
      setParamError(`Candidate ${cloneFromParam ?? "unknown"} carries c = ${cParam}, outside the 100 to 50,000 Ns/m range this page accepts.`);
      return;
    }
    const cand = { id: cloneFromParam ?? "candidate", optimizationId: optIdParam ?? undefined, k_s: parsedKs, c: parsedC };
    setClonedCandidate(cand);
    if (parsedKs !== undefined) {
      setSelectedParamKey("k_s");
      setDeltaMode("absolute");
      setAbsoluteVal(parsedKs);
      setQuestion(`Evaluating optimization candidate ${cand.id} with k_s = ${parsedKs} N/m`);
    } else if (parsedC !== undefined) {
      setSelectedParamKey("c");
      setDeltaMode("absolute");
      setAbsoluteVal(parsedC);
      setQuestion(`Evaluating optimization candidate ${cand.id} with c = ${parsedC} Ns/m`);
    } else {
      setQuestion(`Evaluating optimization candidate ${cand.id}`);
    }
  }, [cloneFromParam, optIdParam, ksParam, cParam]);

  const selectedParamConfig = PARAM_PRESETS.find((p) => p.key === selectedParamKey) ?? PARAM_PRESETS[0];
  const targetVal = deltaMode === "pct" ? selectedParamConfig.defaultVal * (1 + deltaPct / 100) : absoluteVal;

  const selectPreset = (q: PresetQuestion) => {
    setQuestion(q.title);
    setSelectedParamKey(q.param);
    setDeltaMode("pct");
    setDeltaPct(q.deltaPct);
    setAbsoluteVal(Math.round((PARAM_PRESETS.find((p) => p.key === q.param)?.defaultVal ?? 35000) * (1 + q.deltaPct / 100)));
  };

  /**
   * Runs the experiment. The three stages below are the real request states: submitted,
   * waiting on the solver, and complete. No timer invents progress the backend never sent.
   * parent_setup is not sent: the backend runs its own published baseline and returns it
   * in the record, which is what the page shows. No author is sent either, so the page
   * cannot put a person's name on work nobody did.
   */
  const runExperiment = async () => {
    setIsExecuting(true);
    setErrorMsg(null);
    setErrorRef(null);
    setStage("SUBMITTED");
    try {
      const payload: any = {
        question,
        hypothesis: `Sensitivity of body heave and contact patch stability to ${
          deltaMode === "pct" ? `${deltaPct > 0 ? "+" : ""}${deltaPct}%` : `${absoluteVal} ${selectedParamConfig.unit}`
        } in ${selectedParamConfig.label}.`,
        parameter_changes: [{ parameter: selectedParamKey, candidate: targetVal }],
        clone_from: clonedCandidate?.id,
        optimization_id: clonedCandidate?.optimizationId,
      };
      setStage("SOLVING");
      const res = await ExperimentApi.runExperiment(payload);
      setResult(res);
      setStage("COMPLETE");
      setRanAt(res.created_at ?? new Date().toISOString());
    } catch (err: any) {
      const view = describeExperimentError(err);
      setErrorMsg(view.message);
      setErrorRef(view.reference ?? null);
      setStage("FAILED");
    } finally {
      setIsExecuting(false);
    }
  };

  const layers = useStudioLayers("experiment");
  const [activePanel, setActivePanel] = useState<string>("experiment.panel.question");
  const visibility = panelVisibility(layers.mode, EXPERIMENT_PANELS, layers.pinned, activePanel);
  const showPanel = (panelId: string) => {
    setActivePanel(panelId);
    if (layers.mode === "full" && typeof document !== "undefined") {
      document.getElementById(`panel-${panelId}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  const cm = result?.candidate_metrics ?? null;
  const bm = result?.baseline_metrics ?? null;

  const cockpitValue = (id: string): CockpitNumber | null => {
    if (!result) return null;
    switch (id) {
      case "experiment.number.candidate_rms":
        return finite(cm?.rms_body_accel) ? { id, label: "Candidate ride RMS", value: cm!.rms_body_accel.toFixed(3), unit: "m/s²" } : null;
      case "experiment.number.peak_travel":
        return finite(cm?.peak_susp_travel_mm) ? { id, label: "Peak suspension travel", value: cm!.peak_susp_travel_mm.toFixed(1), unit: "mm" } : null;
      case "experiment.number.tire_load_var":
        return finite(cm?.tire_load_variation_n) ? { id, label: "Tire load variation", value: cm!.tire_load_variation_n.toFixed(0), unit: "N" } : null;
      case "experiment.number.constraints":
        return { id, label: "Constraints checked", value: String(result.constraint_details.length), tone: "plain" };
      case "experiment.number.baseline_rms":
        return finite(bm?.rms_body_accel) ? { id, label: "Baseline ride RMS", value: bm!.rms_body_accel.toFixed(3), unit: "m/s²", tone: "plain" } : null;
      case "experiment.number.target":
        return { id, label: `Target ${selectedParamConfig.label}`, value: Math.round(targetVal).toLocaleString("en-US"), unit: selectedParamConfig.unit, tone: "plain" };
      default:
        return null;
    }
  };
  const cockpitNumbers = EXPERIMENT_NUMBERS.map((n) => cockpitValue(n.id)).filter((n): n is CockpitNumber => n !== null);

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

  const deltaRow = (d: MetricDeltaEntry, good: boolean) => (
    <div key={d.key ?? d.metric} className="rounded border border-hairline bg-panel p-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold text-gray-200">{d.metric}</span>
        <span className={`font-mono text-xs font-bold ${good ? "text-signal" : "text-rose-400"}`}>
          {finite(d.delta_pct) ? `${d.delta_pct > 0 ? "+" : ""}${d.delta_pct.toFixed(1)}%` : ""}
        </span>
      </div>
      <div className="font-mono text-xs text-gray-400">
        {finite(d.baseline) ? d.baseline.toFixed(3) : ""} to {finite(d.candidate) ? d.candidate.toFixed(3) : ""}
        {unitText(d.unit) ? ` ${unitText(d.unit)}` : ""}
      </div>
      {d.reason ? <p className="mt-1 text-xs leading-relaxed text-gray-400">{d.reason}</p> : null}
    </div>
  );

  const travelConstraint = result?.constraint_details.find((c) => /travel/i.test(c.constraint)) ?? null;

  return (
    <StudioShell
      pageId="experiment"
      title="One-Click Experiment Builder"
      subtitle="Ask a physical question, change one parameter, and read what the solver said"
      methodLabel="Hypothesis test"
      status={
        result
          ? { label: result.constraints_passed ? "Constraints passed" : "Constraint violated", tone: result.constraints_passed ? "ok" : "warn" }
          : { label: isExecuting ? "Solving" : "Not run", tone: "idle" }
      }
      numbers={cockpitNumbers}
      primaryAction={{ label: isExecuting ? "Solving..." : "Run experiment", onClick: runExperiment, loading: isExecuting }}
      secondaryActions={
        <>
          <LinkButton href="/optimize">Pareto optimizer</LinkButton>
          <LinkButton href="/compare">Compare</LinkButton>
          {clonedCandidate ? (
            <span className="font-mono text-xs text-signal" data-testid="experiment-cloned">
              Candidate {clonedCandidate.id}
            </span>
          ) : null}
        </>
      }
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      inventory={EXPERIMENT_INVENTORY}
      leftCards={
        <>
          <VerdictRail
            status={result ? (result.constraints_passed ? "COMPLETED" : "VIOLATED") : "NOT_RUN"}
            statusLabel={result ? (result.constraints_passed ? "Constraints passed" : "Constraint violated") : isExecuting ? "Solving" : "Not run"}
            solverVersion={result?.solver ?? null}
            heroes={[
              ...(result ? [{ label: "Validation state", value: result.validation_state }] : []),
              ...(result ? [{ label: "Confidence", value: finite(result.confidence) ? result.confidence.toFixed(2) : "not reported" }] : []),
            ]}
          />
          <StudioCard title="Test conditions" testId="experiment-test-conditions">
            <KV
              rows={[
                { label: "Parameter", value: selectedParamConfig.label, mono: false },
                { label: "Baseline value", value: `${selectedParamConfig.defaultVal.toLocaleString("en-US")} ${selectedParamConfig.unit}` },
                { label: "Target value", value: `${Math.round(targetVal).toLocaleString("en-US")} ${selectedParamConfig.unit}` },
                { label: "Change", value: deltaMode === "pct" ? `${deltaPct > 0 ? "+" : ""}${deltaPct}%` : "absolute" },
                ...(result ? [{ label: "Model", value: result.model_version }] : []),
                ...(result ? [{ label: "Setup version", value: result.setup_version }] : []),
              ]}
            />
          </StudioCard>
          {result ? (
            <StudioCard title="Baseline model parameters" testId="experiment-baseline-params">
              <p className="mb-1 text-xs text-gray-400">Returned by the run. These are the numbers the solver actually started from.</p>
              <KV
                rows={Object.entries(result.parent_setup ?? {})
                  .filter(([k, v]) => !k.startsWith("_") && finite(v))
                  .map(([k, v]) => ({ label: k, value: String(v) }))}
              />
            </StudioCard>
          ) : null}
          {clonedCandidate ? (
            <Callout title="Cloned candidate" testId="cloned-candidate-banner">
              <div className="space-y-1">
                <div className="font-mono text-xs text-gray-200">{clonedCandidate.id}</div>
                {clonedCandidate.optimizationId ? <div className="text-xs text-gray-400">From optimization {clonedCandidate.optimizationId}</div> : null}
                {clonedCandidate.k_s !== undefined ? <div className="font-mono text-xs text-gray-400">k_s {clonedCandidate.k_s} N/m</div> : null}
                {clonedCandidate.c !== undefined ? <div className="font-mono text-xs text-gray-400">c {clonedCandidate.c} Ns/m</div> : null}
              </div>
            </Callout>
          ) : null}
        </>
      }
      cockpitEmpty="No numbers yet. Run the experiment to fill the cockpit."
      numbersColumn={{
        rows: [
          { label: "Parameter", value: selectedParamConfig.label },
          { label: "Target", value: Math.round(targetVal).toLocaleString("en-US"), unit: selectedParamConfig.unit },
          ...(result ? [{ label: "Baseline RMS", value: num(bm?.rms_body_accel, 3, "m/s²") ?? "" }] : []),
          ...(result ? [{ label: "Candidate RMS", value: num(cm?.rms_body_accel, 3, "m/s²") ?? "" }] : []),
          ...(result ? [{ label: "Peak travel", value: num(cm?.peak_susp_travel_mm, 1, "mm") ?? "" }] : []),
          ...(result ? [{ label: "Constraints", value: `${result.constraint_details.filter((c) => c.passed).length} of ${result.constraint_details.length}` }] : []),
        ].filter((r) => r.value !== ""),
        allInputs: (
          <div className="space-y-2 text-xs" data-testid="experiment-inputs">
            <label className="block text-gray-400">
              Parameter
              <select value={selectedParamKey} onChange={(e) => setSelectedParamKey(e.target.value)} className={INPUT}>
                {PARAM_PRESETS.map((p) => (
                  <option key={p.key} value={p.key}>
                    {p.label}
                  </option>
                ))}
              </select>
            </label>
            <div className="flex gap-1">
              <button type="button" onClick={() => setDeltaMode("pct")} className={`${BTN} flex-1 ${deltaMode === "pct" ? "border-signal text-signal" : ""}`}>
                Percent
              </button>
              <button type="button" onClick={() => setDeltaMode("absolute")} className={`${BTN} flex-1 ${deltaMode === "absolute" ? "border-signal text-signal" : ""}`}>
                Absolute
              </button>
            </div>
            {deltaMode === "pct" ? (
              <ParamSlider label="Change" value={deltaPct} min={-50} max={50} step={1} unit="%" onChange={setDeltaPct} />
            ) : (
              <label className="block text-gray-400">
                Value ({selectedParamConfig.unit})
                <input type="number" value={absoluteVal} step={selectedParamConfig.step} onChange={(e) => setAbsoluteVal(Number(e.target.value))} className={INPUT} />
              </label>
            )}
            <button type="button" onClick={runExperiment} disabled={isExecuting} className={`${BTN_PRIMARY} w-full`}>
              {isExecuting ? "Solving..." : "Run experiment"}
            </button>
          </div>
        ),
      }}
      footer={{
        build: result?.model_version ?? "Experiment pipeline",
        runAt: ranAt,
        acceptance: result ? result.validation_state : null,
      }}
    >
      <div className="flex flex-col gap-3">
        {paramError ? (
          <Callout tone="bad" title="Candidate parameter rejected" role="alert" testId="experiment-param-error">
            <div className="flex items-start justify-between gap-3">
              <span>{paramError}</span>
              <LinkButton href="/optimize">Back to optimizer</LinkButton>
            </div>
          </Callout>
        ) : null}
        {errorMsg ? (
          <Callout tone="bad" title="Experiment failed" role="alert" testId="experiment-error">
            <div className="flex items-start justify-between gap-3">
              <span>
                {errorMsg}
                {errorRef ? <span className="mt-1 block font-mono text-xs text-gray-400">Reference {errorRef}</span> : null}
              </span>
              <button type="button" onClick={runExperiment} className={BTN}>
                <RotateCcw size={11} /> Retry
              </button>
            </div>
          </Callout>
        ) : null}

        <div className="rounded border border-hairline bg-panel">
          <div className="space-y-3 p-2">
            {frame(
              "experiment.panel.question",
              "experiment-panel-question",
              "Engineering question",
              <div className="space-y-2">
                <div className="flex flex-col gap-2 sm:flex-row">
                  <input type="text" value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="What does this change do to the car?" className={INPUT} data-testid="experiment-question" />
                  <button type="button" onClick={runExperiment} disabled={isExecuting} className={`${BTN_PRIMARY} shrink-0`}>
                    <Play size={12} /> {isExecuting ? "Solving..." : "Run"}
                  </button>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-xs text-gray-500">Presets</span>
                  {PRESET_QUESTIONS.map((q) => (
                    <button key={q.id} type="button" onClick={() => selectPreset(q)} className={BTN}>
                      {q.title}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {frame(
              "experiment.panel.controls",
              "experiment-panel-controls",
              "Parameter to test",
              <Group title={`${selectedParamConfig.label} (${selectedParamConfig.unit})`} aside={<Tag tone="lime">{deltaMode === "pct" ? `${deltaPct > 0 ? "+" : ""}${deltaPct}%` : "absolute"}</Tag>}>
                <KV
                  rows={[
                    { label: "Baseline", value: `${selectedParamConfig.defaultVal.toLocaleString("en-US")} ${selectedParamConfig.unit}` },
                    { label: "Target", value: `${Math.round(targetVal).toLocaleString("en-US")} ${selectedParamConfig.unit}` },
                  ]}
                />
              </Group>
            )}

            {frame(
              "experiment.panel.pipeline",
              "experiment-panel-pipeline",
              "Pipeline stages",
              <div className="space-y-1.5">
                {[
                  { key: "SUBMITTED", label: "Request submitted", detail: "POST /api/v1/experiments/run with the question and the one parameter change." },
                  { key: "SOLVING", label: "Solver running", detail: "The backend solves the quarter-car model and checks the constraints." },
                  { key: "COMPLETE", label: "Record persisted", detail: result ? `Result hash ${result.result_hash.slice(0, 12)}... stored with the setup it came from.` : "Result hash is stored with the setup it came from." },
                ].map((s) => {
                  const order = ["IDLE", "SUBMITTED", "SOLVING", "COMPLETE"];
                  const done = result ? order.indexOf(s.key) <= order.indexOf(stage === "FAILED" ? "SUBMITTED" : stage) : false;
                  return (
                    <div key={s.key} className={`rounded border p-2 ${done ? "border-signal/40 bg-panel" : "border-hairline bg-panel"}`} data-testid={`experiment-stage-${s.key.toLowerCase()}`}>
                      <div className="flex items-center justify-between gap-2">
                        <span className={`text-xs font-semibold ${done ? "text-signal" : "text-gray-300"}`}>{s.label}</span>
                        <span className="font-mono text-xs text-gray-500">{done ? "done" : stage === "FAILED" ? "failed" : isExecuting ? "waiting" : "not run"}</span>
                      </div>
                      <p className="text-xs text-gray-400">{s.detail}</p>
                    </div>
                  );
                })}
                <p className="text-xs text-gray-500">The backend does not stream stage progress, so the page shows the request state and nothing more.</p>
              </div>
            )}

            {frame(
              "experiment.panel.result",
              "experiment-panel-result",
              "Result",
              result ? (
                <div className="space-y-3">
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    {[
                      { label: "Ride RMS accel", value: num(cm?.rms_body_accel, 3, "m/s²"), base: num(bm?.rms_body_accel, 3) },
                      { label: "Peak suspension travel", value: num(cm?.peak_susp_travel_mm, 1, "mm"), base: null },
                      { label: "Tire load variation", value: num(cm?.tire_load_variation_n, 0, "N"), base: null },
                      { label: "Constraints", value: `${result.constraint_details.filter((c) => c.passed).length} of ${result.constraint_details.length} pass`, base: null },
                    ].map((m) => (
                      <div key={m.label} className="rounded border border-hairline bg-panel p-2">
                        <div className="text-xs uppercase tracking-wide text-gray-500">{m.label}</div>
                        <div className="font-mono text-base font-semibold text-white">{m.value ?? "not reported"}</div>
                        {m.base ? <div className="font-mono text-xs text-gray-500">baseline {m.base}</div> : null}
                      </div>
                    ))}
                  </div>
                  {travelConstraint ? (
                    <div className="text-xs text-gray-400">
                      Travel limit the run checked: {travelConstraint.limit}
                      {travelConstraint.actual ? `, measured ${travelConstraint.actual}` : ""}.
                    </div>
                  ) : null}
                  <Callout title="What the run recommends">
                    <p className="break-words text-sm leading-relaxed text-gray-200">{result.recommendation}</p>
                    <div className="mt-1 break-all font-mono text-xs text-gray-400">Result hash {result.result_hash}</div>
                  </Callout>
                  <KV
                    rows={[
                      { label: "Solver", value: result.solver },
                      { label: "Backend", value: result.backend },
                      { label: "Model version", value: result.model_version },
                      { label: "Validation", value: result.validation_state },
                    ]}
                  />
                </div>
              ) : (
                <p className="text-xs text-gray-400">No result yet. Run the experiment to see the candidate metrics and the record hash.</p>
              )
            )}

            {frame(
              "experiment.panel.tradeoffs",
              "experiment-panel-tradeoffs",
              "What improved and what got worse",
              result ? (
                <div className="grid gap-2 md:grid-cols-2">
                  <Group title={`Improved (${result.improvements.length})`} aside={<Tag tone="lime">better</Tag>}>
                    {result.improvements.length ? result.improvements.map((d) => deltaRow(d, true)) : <p className="text-xs text-gray-400">The run reported no improvement.</p>}
                  </Group>
                  <Group title={`Got worse (${result.regressions.length})`} aside={<Tag tone="bad">worse</Tag>}>
                    {result.regressions.length ? result.regressions.map((d) => deltaRow(d, false)) : <p className="text-xs text-gray-400">The run reported no regression.</p>}
                  </Group>
                </div>
              ) : (
                <p className="text-xs text-gray-400">Tradeoffs appear after a run.</p>
              )
            )}

            {frame(
              "experiment.panel.causality",
              "experiment-panel-causality",
              "Causality chain and constraints",
              result ? (
                <div className="grid gap-3 md:grid-cols-2">
                  <Group title="Causality chain" aside={<span className="text-xs text-gray-500">{result.causal_chain.length} steps</span>}>
                    <ol className="space-y-1.5">
                      {result.causal_chain.map((step, i) => (
                        <li key={i} className="flex gap-2">
                          <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full border border-hairline font-mono text-xs text-signal">{i + 1}</span>
                          <span className="text-xs leading-relaxed text-gray-300">{step}</span>
                        </li>
                      ))}
                    </ol>
                  </Group>
                  <Group title="Constraints">
                    <div className="space-y-1.5">
                      {result.constraint_details.map((cd, i) => (
                        <div key={i} className="rounded border border-hairline bg-panel p-2">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs text-gray-200">{cd.constraint}</span>
                            <Tag tone={cd.passed ? "lime" : "bad"}>{cd.passed ? "pass" : "violation"}</Tag>
                          </div>
                          <div className="font-mono text-xs text-gray-400">
                            limit {cd.limit}
                            {cd.actual ? `, actual ${cd.actual}` : ""}
                          </div>
                        </div>
                      ))}
                    </div>
                  </Group>
                  <div className="md:col-span-2">
                    <LinkButton href={`/compare?exp_id=${result.id}&candidate=${encodeURIComponent(JSON.stringify(result.candidate_setup))}`} testId="btn-test-in-compare">
                      <Zap size={11} /> Test this change in the full car
                    </LinkButton>
                  </div>
                </div>
              ) : (
                <p className="text-xs text-gray-400">The causality chain and the constraint checks appear after a run.</p>
              )
            )}
          </div>
          <PanelChips panels={EXPERIMENT_PANELS} activeId={activePanel} pinned={layers.pinned} onShow={showPanel} onPin={layers.pin} variant="in-card" />
        </div>
      </div>
    </StudioShell>
  );
}

export default function ExperimentPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-black p-8 font-mono text-gray-400">Loading the experiment builder...</div>}>
      <PlanGate required="PRO" feature="Engineering Experimentation Lab">
        <ExperimentContent />
      </PlanGate>
    </Suspense>
  );
}
