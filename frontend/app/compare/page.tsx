"use client";

import React, { useState, useEffect, Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { Play, RotateCcw, Zap } from "lucide-react";
import PlanGate from "../../components/PlanGate";
import StudioShell from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import PanelChips from "../../components/studio/PanelChips";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { panelClassName, panelVisibility } from "../../components/studio/viewMode";
import type { CockpitNumber } from "../../components/studio/StudioShell";
import VerdictRail from "../../components/v2/VerdictRail";
import { BTN, BTN_PRIMARY, Callout, Group, INPUT, KV, LinkButton, PanelFrame, Tag } from "../../components/workflow/parts";
import { COMPARE_INVENTORY, COMPARE_NUMBERS, COMPARE_PANELS } from "./inventory";
import { ExperimentApi, DeepComparisonResponse, MetricDeltaEntry, formatApiError } from "../../lib/api_client";
import { batchRunPolicy, browserStorage, COMPARE_LAST_RUN_KEY, loadLastRun, saveLastRun } from "../../lib/batchRunControl";
import { useBatchRunControl } from "../../lib/useBatchRunControl";

const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
/** A unit the run reports as "-" is dimensionless, so it is left off rather than printed as a dash. */
const unitText = (u?: string): string => (u && u.trim() !== "-" && u.trim() !== "" ? u : "");

/** What the page keeps so a return visit shows the last comparison instead of an empty shell. */
interface StoredComparison {
  setupA: Record<string, number>;
  setupB: Record<string, number>;
  presetId: string;
  result: DeepComparisonResponse;
  ranAt: string;
}

interface PresetComparison {
  id: string;
  label: string;
  setupA: Record<string, number>;
  setupB: Record<string, number>;
}

/** Baseline values published by the backend model; the presets start from them. */
const PRESETS: PresetComparison[] = [
  {
    id: "comp-1",
    label: "Stiffer spring and damper",
    setupA: { k_s: 35000, c: 2200, m_s: 320, k_t: 220000, k_arb_f: 16000 },
    setupB: { k_s: 42000, c: 2600, m_s: 320, k_t: 220000, k_arb_f: 18500 },
  },
  {
    id: "comp-2",
    label: "Softer spring, same damper",
    setupA: { k_s: 35000, c: 2200, m_s: 320, k_t: 220000, k_arb_f: 16000 },
    setupB: { k_s: 31000, c: 2200, m_s: 320, k_t: 220000, k_arb_f: 16000 },
  },
];

function CompareContent() {
  const searchParams = useSearchParams();
  const [setupA, setSetupA] = useState<Record<string, number>>(PRESETS[0].setupA);
  const [setupB, setSetupB] = useState<Record<string, number>>(PRESETS[0].setupB);
  const [presetId, setPresetId] = useState(PRESETS[0].id);
  const [isLoading, setIsLoading] = useState(false);
  const [result, setResult] = useState<DeepComparisonResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [durableExpId, setDurableExpId] = useState<string | null>(null);
  const [ranAt, setRanAt] = useState<string | null>(null);

  // An A/B comparison is two solver runs. It happens when the user asks, and the
  // guard refuses a second start while one is in flight, so a double click on Run
  // or a preset cannot buy two comparisons.
  const batchRun = useBatchRunControl(batchRunPolicy.compare.cooldownMs);

  const run = async (a: Record<string, number> = setupA, b: Record<string, number> = setupB) => {
    if (!batchRun.tryStart()) {
      return;
    }
    setIsLoading(true);
    setError(null);
    let failed = false;
    try {
      const res = await ExperimentApi.compareSetups({ setup_a: a, setup_b: b });
      const ranAtIso = new Date().toISOString();
      setResult(res);
      setRanAt(ranAtIso);
      saveLastRun<StoredComparison>(
        COMPARE_LAST_RUN_KEY,
        { setupA: a, setupB: b, presetId, result: res, ranAt: ranAtIso },
        browserStorage(),
      );
    } catch (err: any) {
      failed = true;
      setError(formatApiError ? formatApiError(err, "compare setups") : err?.message ?? "Comparison failed.");
      setResult(null);
    } finally {
      setIsLoading(false);
      batchRun.finish(failed ? "failed" : "completed");
    }
  };

  // A stored experiment loads its own baseline and candidate; nothing is merged in.
  // With no experiment id nothing runs: the page used to compare the first preset
  // against itself on mount, which cost two solves before anyone asked. The last
  // comparison is restored instead so the panels are not empty on a return visit.
  useEffect(() => {
    const expId = searchParams.get("exp_id");
    if (!expId) {
      const stored = loadLastRun<StoredComparison>(COMPARE_LAST_RUN_KEY, browserStorage());
      if (!stored) return;
      setSetupA(stored.value.setupA);
      setSetupB(stored.value.setupB);
      setPresetId(stored.value.presetId);
      setResult(stored.value.result);
      setRanAt(stored.value.ranAt);
      return;
    }
    setDurableExpId(expId);
    setIsLoading(true);
    ExperimentApi.getExperiment(expId)
      .then((exp) => {
        if (!exp?.parent_setup || !exp?.candidate_setup) throw new Error("Experiment record has no baseline or candidate setup.");
        setSetupA(exp.parent_setup);
        setSetupB(exp.candidate_setup);
        run(exp.parent_setup as Record<string, number>, exp.candidate_setup as Record<string, number>);
      })
      .catch((err: any) => {
        setIsLoading(false);
        setError(`Could not load experiment ${expId}: ${err?.message ?? "not found"}. Open the experiment builder to run one, or pick a preset.`);
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams]);

  const applyPreset = (p: PresetComparison) => {
    setPresetId(p.id);
    setSetupA(p.setupA);
    setSetupB(p.setupB);
    run(p.setupA, p.setupB);
  };

  const layers = useStudioLayers("compare");
  const [activePanel, setActivePanel] = useState<string>("compare.panel.changed");
  const visibility = panelVisibility(layers.mode, COMPARE_PANELS, layers.pinned, activePanel);
  const showPanel = (panelId: string) => {
    setActivePanel(panelId);
    if (layers.mode === "full" && typeof document !== "undefined") {
      document.getElementById(`panel-${panelId}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  const verdictLabel = result
    ? result.verdict === "NO_CHANGE"
      ? "No change"
      : result.verdict.replace(/_/g, " ").toLowerCase()
    : null;

  // The backend returns confidence as an object (score_pct / rating / rationale) and sets
  // score_pct to null when the run does not score itself. Show it only when a score was
  // actually reported, never a default.
  const confidencePct = ((): number | null => {
    const c = result?.confidence as unknown;
    if (typeof c === "number") return Number.isFinite(c) ? c : null;
    if (c && typeof c === "object" && "score_pct" in (c as Record<string, unknown>)) {
      const v = (c as { score_pct?: unknown }).score_pct;
      return typeof v === "number" && Number.isFinite(v) ? v : null;
    }
    return null;
  })();

  const cockpitValue = (id: string): CockpitNumber | null => {
    if (!result) return null;
    switch (id) {
      case "compare.number.verdict":
        return verdictLabel ? { id, label: "Verdict", value: verdictLabel, tone: "plain" } : null;
      case "compare.number.improved":
        return { id, label: "Metrics improved", value: String(result.what_improved?.length ?? 0), tone: "plain" };
      case "compare.number.worse":
        return { id, label: "Metrics worse", value: String(result.what_got_worse?.length ?? 0), tone: "plain" };
      case "compare.number.changed":
        return { id, label: "Parameters changed", value: String(result.what_changed?.length ?? 0), tone: "plain" };
      case "compare.number.confidence":
        return confidencePct != null ? { id, label: "Confidence", value: confidencePct.toFixed(1), unit: "%", tone: "plain" } : null;
      case "compare.number.r2":
        return finite(result.evidence?.correlation_r2) ? { id, label: "Correlation R²", value: result.evidence.correlation_r2.toFixed(2), tone: "plain" } : null;
      default:
        return null;
    }
  };
  const cockpitNumbers = COMPARE_NUMBERS.map((n) => cockpitValue(n.id)).filter((n): n is CockpitNumber => n !== null);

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

  const deltaCard = (d: MetricDeltaEntry, good: boolean) => (
    <div key={d.key ?? d.metric} className="w-full rounded border border-hairline bg-panel p-2 sm:w-[calc(50%-0.25rem)]">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold text-gray-200">{d.metric}</span>
        <span className={`font-mono text-xs font-bold ${good ? "text-signal" : "text-rose-400"}`}>
          {finite(d.delta_pct) ? `${d.delta_pct > 0 ? "+" : ""}${d.delta_pct.toFixed(1)}%` : ""}
        </span>
      </div>
      <div className="font-mono text-xs text-gray-400">
        A {finite(d.baseline) ? d.baseline.toFixed(3) : ""} to B {finite(d.candidate) ? d.candidate.toFixed(3) : ""}
        {unitText(d.unit) ? ` ${unitText(d.unit)}` : ""}
      </div>
      {d.reason ? <p className="mt-1 text-xs leading-relaxed text-gray-400">{d.reason}</p> : null}
    </div>
  );

  const setupKeys = Array.from(new Set([...Object.keys(setupA ?? {}), ...Object.keys(setupB ?? {})])).filter((k) => !k.startsWith("_"));

  return (
    <StudioShell
      pageId="compare"
      title="Setup Comparison"
      subtitle="Two setups, one solver: what changed, what improved, what got worse"
      methodLabel="Deep comparison"
      status={result ? { label: verdictLabel ?? "compared", tone: result.constraints_passed ? "ok" : "warn" } : { label: isLoading ? "Comparing" : "Not run", tone: "idle" }}
      numbers={cockpitNumbers}
      primaryAction={{ label: isLoading ? "Comparing..." : "Run comparison", onClick: () => run(), loading: isLoading }}
      secondaryActions={
        <>
          <LinkButton href="/experiment">Experiment builder</LinkButton>
          <LinkButton href="/optimize">Pareto optimizer</LinkButton>
          {durableExpId ? <span className="font-mono text-xs text-signal">Experiment {durableExpId}</span> : null}
        </>
      }
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      inventory={COMPARE_INVENTORY}
      leftCards={
        <>
          <VerdictRail
            status={result ? (result.constraints_passed ? "COMPLETED" : "VIOLATED") : "NOT_RUN"}
            statusLabel={result ? (result.constraints_passed ? "Constraints passed" : "Constraint violated") : isLoading ? "Comparing" : "Not run"}
            solverVersion={result?.evidence?.solver ?? null}
            heroes={[
              ...(result ? [{ label: "Validation state", value: result.validation_state }] : []),
              ...(verdictLabel ? [{ label: "Verdict", value: verdictLabel }] : []),
            ]}
          />
          <StudioCard title="Setups under comparison" testId="compare-test-conditions">
            <div className="space-y-1">
              {setupKeys.map((k) => (
                <div key={k} className="flex flex-wrap items-baseline justify-between gap-x-2 break-words font-mono text-xs">
                  <span className="text-gray-400">{k}</span>
                  <span className="text-gray-100">
                    {finite(setupA?.[k]) ? setupA[k] : "not set"} to {finite(setupB?.[k]) ? setupB[k] : "not set"}
                  </span>
                </div>
              ))}
            </div>
          </StudioCard>
          <StudioCard title="Preset comparisons" testId="compare-presets">
            <div className="flex flex-wrap gap-1.5">
              {PRESETS.map((p) => (
                <button key={p.id} type="button" onClick={() => applyPreset(p)} className={`${BTN} ${presetId === p.id ? "border-signal text-signal" : ""}`}>
                  {p.label}
                </button>
              ))}
            </div>
          </StudioCard>
        </>
      }
      numbersColumn={{
        rows: [
          ...(result ? [{ label: "Verdict", value: verdictLabel ?? "" }] : []),
          ...(result ? [{ label: "Improved", value: String(result.what_improved?.length ?? 0), unit: "metrics" }] : []),
          ...(result ? [{ label: "Worse", value: String(result.what_got_worse?.length ?? 0), unit: "metrics" }] : []),
          ...(result ? [{ label: "Changed", value: String(result.what_changed?.length ?? 0), unit: "parameters" }] : []),
          ...(confidencePct != null ? [{ label: "Confidence", value: confidencePct.toFixed(1), unit: "%" }] : []),
          ...(result && finite(result.evidence?.correlation_r2) ? [{ label: "Correlation R²", value: result.evidence.correlation_r2.toFixed(2) }] : []),
        ].filter((r) => r.value !== ""),
        allInputs: (
          <div className="space-y-2 text-xs" data-testid="compare-inputs">
            {setupKeys.map((k) => (
              <label key={k} className="block text-gray-400">
                {k}: setup B
                <input
                  type="number"
                  value={finite(setupB?.[k]) ? setupB[k] : ""}
                  onChange={(e) => setSetupB({ ...setupB, [k]: Number(e.target.value) })}
                  className={INPUT}
                />
              </label>
            ))}
            <button type="button" onClick={() => run()} disabled={isLoading} className={`${BTN_PRIMARY} w-full`}>
              {isLoading ? "Comparing..." : "Run comparison"}
            </button>
          </div>
        ),
      }}
      footer={{
        build: result?.evidence?.solver ?? "Deep comparison",
        runAt: ranAt,
        acceptance: result ? result.validation_state : null,
      }}
    >
      <div className="flex flex-col gap-3">
        {error ? (
          <Callout tone="bad" title="Comparison failed" role="alert" testId="compare-error">
            <div className="flex items-start justify-between gap-3">
              <span>{error}</span>
              <button type="button" onClick={() => run()} className={BTN}>
                <RotateCcw size={11} /> Retry
              </button>
            </div>
          </Callout>
        ) : null}

        <div className="rounded border border-hairline bg-panel">
          <div className="space-y-3 p-2">
            {frame(
              "compare.panel.changed",
              "compare-panel-changed",
              "1. What changed",
              result?.what_changed?.length ? (
                <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                  {result.what_changed.map((c) => (
                    <div key={c.parameter} className="rounded border border-hairline bg-panel p-2">
                      <div className="text-xs font-semibold text-gray-200">{c.parameter}</div>
                      <div className="font-mono text-xs text-gray-400">
                        A {finite(c.setup_a) ? c.setup_a : "not set"} to B {finite(c.setup_b) ? c.setup_b : "not set"} {c.unit}
                      </div>
                      {finite(c.delta_pct) ? <div className="font-mono text-xs text-signal">{c.delta_pct > 0 ? "+" : ""}{c.delta_pct.toFixed(1)}%</div> : null}
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-gray-400">{result ? "The run reported no parameter difference between the two setups." : "Run a comparison to see which parameters differ."}</p>
              )
            )}

            {frame(
              "compare.panel.improved",
              "compare-panel-improved",
              "2. What improved",
              result ? (
                result.what_improved?.length ? (
                  <div className="flex flex-wrap gap-2">{result.what_improved.filter((d) => (d.metric ?? "").trim() !== "").map((d) => deltaCard(d, true))}</div>
                ) : (
                  <p className="text-xs text-gray-400">The run reported no improvement in setup B.</p>
                )
              ) : (
                <p className="text-xs text-gray-400">Nothing to show until a comparison runs.</p>
              )
            )}

            {frame(
              "compare.panel.worse",
              "compare-panel-worse",
              "3. What got worse",
              result ? (
                result.what_got_worse?.length ? (
                  <div className="flex flex-wrap gap-2">{result.what_got_worse.filter((d) => (d.metric ?? "").trim() !== "").map((d) => deltaCard(d, false))}</div>
                ) : (
                  <p className="text-xs text-gray-400">The run reported no regression in setup B.</p>
                )
              ) : (
                <p className="text-xs text-gray-400">Nothing to show until a comparison runs.</p>
              )
            )}

            {frame(
              "compare.panel.causality",
              "compare-panel-causality",
              "4. Causality chain",
              result?.engineering_causality?.length ? (
                <ol className="space-y-1.5">
                  {result.engineering_causality.map((step, i) => (
                    <li key={i} className="flex gap-2">
                      <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full border border-hairline font-mono text-xs text-signal">{i + 1}</span>
                      <span className="text-xs leading-relaxed text-gray-300">{step}</span>
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="text-xs text-gray-400">{result ? "The run returned no causality steps." : "Run a comparison to see the chain."}</p>
              )
            )}

            {frame(
              "compare.panel.evidence",
              "compare-panel-evidence",
              "5. Evidence and constraints",
              result ? (
                <div className="grid gap-3 md:grid-cols-2">
                  <Group title="Evidence">
                    <div className="space-y-1.5">
                      {[
                        { label: "Solver", value: result.evidence?.solver ?? "not reported" },
                        { label: "Correlation R²", value: finite(result.evidence?.correlation_r2) ? result.evidence.correlation_r2.toFixed(3) : "the run reports none" },
                        { label: "Benchmarks", value: result.evidence?.benchmarks ?? "not reported" },
                        { label: "Validation state", value: result.validation_state },
                      ].map((r) => (
                        <div key={r.label}>
                          <div className="text-xs text-gray-500">{r.label}</div>
                          <div className="break-words font-mono text-xs text-gray-100">{r.value}</div>
                        </div>
                      ))}
                    </div>
                  </Group>
                  <Group title={`Constraints (${result.constraint_details.filter((c) => c.passed).length} of ${result.constraint_details.length} pass)`}>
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
                </div>
              ) : (
                <p className="text-xs text-gray-400">Evidence and constraint checks appear after a comparison.</p>
              )
            )}

            {frame(
              "compare.panel.limits",
              "compare-panel-limits",
              "6. What this comparison cannot claim",
              result ? (
                <div className="space-y-2">
                  <Callout title="Validation status">
                    <p className="text-xs leading-relaxed text-gray-200">
                      {result.validation_state === "VALIDATED"
                        ? "The run reports this comparison as validated."
                        : "The model has not been correlated against physical track or rig data, so this comparison ranks model output, not measured behaviour."}
                    </p>
                  </Callout>
                  {result.evidence?.limitations?.length ? (
                    <Group title="Limitations the run reports">
                      <ul className="space-y-1">
                        {result.evidence.limitations.map((lim, i) => (
                          <li key={i} className="text-xs leading-relaxed text-gray-300">
                            {lim}
                          </li>
                        ))}
                      </ul>
                    </Group>
                  ) : (
                    <p className="text-xs text-gray-400">The run reports no limitations for this comparison.</p>
                  )}
                  <div className="pt-1">
                    <LinkButton href={`/experiment?candidate=${encodeURIComponent(JSON.stringify(setupB))}`} testId="btn-test-in-experiment">
                      <Zap size={11} /> Test this change in the builder
                    </LinkButton>
                  </div>
                </div>
              ) : (
                <p className="text-xs text-gray-400">Run a comparison to see what it can and cannot claim.</p>
              )
            )}
          </div>
          <PanelChips panels={COMPARE_PANELS} activeId={activePanel} pinned={layers.pinned} onShow={showPanel} onPin={layers.pin} variant="in-card" />
        </div>
      </div>
    </StudioShell>
  );
}

export default function ComparePage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-black p-8 font-mono text-gray-400">Loading the comparison...</div>}>
      <PlanGate required="PRO" feature="Deep Setup Comparison">
        <CompareContent />
      </PlanGate>
    </Suspense>
  );
}
