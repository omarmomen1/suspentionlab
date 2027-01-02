"use client";

import React, { useState } from "react";
import { Play, Copy, Download } from "lucide-react";
import PlanGate from "../../components/PlanGate";
import StudioShell from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import PanelChips from "../../components/studio/PanelChips";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { panelClassName, panelVisibility } from "../../components/studio/viewMode";
import type { CockpitNumber } from "../../components/studio/StudioShell";
import VerdictRail from "../../components/v2/VerdictRail";
import { BTN, BTN_PRIMARY, Callout, Group, INPUT, LinkButton, PanelFrame, Tag } from "../../components/workflow/parts";
import { CAE_INVENTORY, CAE_NUMBERS, CAE_PANELS } from "./inventory";
import { CaeApi, CaeNormalizedDataset, CaeSolverComparisonResult, CaeExportResponse, formatApiError } from "../../lib/api_client";

const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

/**
 * A short synthetic trace so the page can be tried without a file. It is labelled as a
 * sample everywhere it appears; it is never presented as a result or as the user's data.
 */
const SAMPLE_TRACE_CSV = `time,ddz_s,susp_travel,tire_load
0.00,0.000,0.0000,4120.2
0.01,0.120,0.0012,4145.8
0.02,0.450,0.0035,4210.1
0.03,0.890,0.0068,4320.5
0.04,1.420,0.0105,4480.0
0.05,1.980,0.0142,4650.4
0.06,2.350,0.0175,4790.2
0.07,2.480,0.0198,4850.1
0.08,2.320,0.0205,4780.0
0.09,1.890,0.0195,4610.3
0.10,1.250,0.0168,4380.7
0.11,0.520,0.0125,4120.0
0.12,-0.180,0.0075,3890.4
0.13,-0.750,0.0028,3720.1
0.14,-1.120,-0.0010,3610.8
0.15,-1.280,-0.0035,3570.2
0.16,-1.190,-0.0048,3600.0
0.17,-0.920,-0.0049,3690.5
0.18,-0.550,-0.0039,3820.2
0.19,-0.180,-0.0022,3980.0
0.20,0.120,-0.0005,4115.0`;

/** Model baseline values, published by the backend. Shown as the setup that is sent, not as a result. */
const BASELINE_PARAMS = { m_s: 320.0, m_u: 45.0, k_s: 35000.0, c: 2200.0, k_t: 220000.0, MR: 0.85 };

function CaeContent() {
  const [sourceTool, setSourceTool] = useState("MSC Adams");
  const [version, setVersion] = useState("Adams 2024.1");
  const [solver, setSolver] = useState("WSTIFF");
  const [csvTrace, setCsvTrace] = useState(SAMPLE_TRACE_CSV);
  const [params, setParams] = useState<Record<string, number>>({ ...BASELINE_PARAMS });

  const [importing, setImporting] = useState(false);
  const [dataset, setDataset] = useState<CaeNormalizedDataset | null>(null);
  const [importError, setImportError] = useState<string | null>(null);

  const [comparing, setComparing] = useState(false);
  const [comparison, setComparison] = useState<CaeSolverComparisonResult | null>(null);
  const [compareError, setCompareError] = useState<string | null>(null);

  const [exporting, setExporting] = useState(false);
  const [deck, setDeck] = useState<CaeExportResponse | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const importPayload = () => ({
    source_tool: sourceTool,
    version,
    solver,
    parameters: params,
    raw_trace_csv: csvTrace,
    execution_environment: "External CAE host",
  });

  const runImport = async () => {
    setImporting(true);
    setImportError(null);
    try {
      setDataset(await CaeApi.importExternal(importPayload() as any));
    } catch (err: any) {
      setImportError(formatApiError(err, "import CAE trace"));
      setDataset(null);
    } finally {
      setImporting(false);
    }
  };

  const runCompare = async () => {
    setComparing(true);
    setCompareError(null);
    try {
      setComparison(await CaeApi.compareSolvers({ import_payload: importPayload(), override_native_params: params } as any));
    } catch (err: any) {
      setCompareError(formatApiError(err, "compare solvers"));
      setComparison(null);
    } finally {
      setComparing(false);
    }
  };

  const runExport = async (format: "adams_adm" | "adams_cmd" | "adams_py" | "matlab_m") => {
    setExporting(true);
    setExportError(null);
    try {
      setDeck(await CaeApi.exportDeck(format, params));
    } catch (err: any) {
      // A plan refusal or a render failure has to be visible, not swallowed.
      setExportError(formatApiError(err, "export deck"));
      setDeck(null);
    } finally {
      setExporting(false);
    }
  };

  const layers = useStudioLayers("cae");
  const [activePanel, setActivePanel] = useState<string>("cae.panel.import");
  const visibility = panelVisibility(layers.mode, CAE_PANELS, layers.pinned, activePanel);
  const showPanel = (panelId: string) => {
    setActivePanel(panelId);
    if (layers.mode === "full" && typeof document !== "undefined") {
      document.getElementById(`panel-${panelId}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  // The import response carries the trace summaries under kpis, not at the top level
  // (the client type says otherwise, so read both and never print an undefined).
  const kpis: Record<string, number> = ((dataset as any)?.kpis ?? {}) as Record<string, number>;
  const sampleCount = finite((dataset as any)?.sample_count) ? (dataset as any).sample_count : finite(kpis.sample_count) ? kpis.sample_count : null;
  const dtMean = finite((dataset as any)?.dt_mean) ? (dataset as any).dt_mean : finite(kpis.dt_mean) ? kpis.dt_mean : null;
  const timeStart = finite((dataset as any)?.time_start) ? (dataset as any).time_start : finite(kpis.time_start) ? kpis.time_start : null;
  const timeEnd = finite((dataset as any)?.time_end) ? (dataset as any).time_end : finite(kpis.time_end) ? kpis.time_end : null;
  const duration = finite(timeStart) && finite(timeEnd) ? timeEnd - timeStart : finite(kpis.duration_s) ? kpis.duration_s : null;

  const worstR2 = comparison
    ? Math.min(...Object.values(comparison.channel_metrics ?? {}).map((m) => m.r_squared).filter((v) => finite(v)))
    : null;

  const cockpitValue = (id: string): CockpitNumber | null => {
    switch (id) {
      case "cae.number.samples":
        return finite(sampleCount) ? { id, label: "Samples imported", value: String(sampleCount), tone: "plain" } : null;
      case "cae.number.channels":
        return dataset?.channels_present?.length ? { id, label: "Channels mapped", value: String(dataset.channels_present.length), tone: "plain" } : null;
      case "cae.number.dt":
        return finite(dtMean) ? { id, label: "Mean sample interval", value: dtMean.toFixed(4), unit: "s" } : null;
      case "cae.number.span":
        return finite(duration) ? { id, label: "Time span", value: duration.toFixed(2), unit: "s" } : null;
      case "cae.number.worst_r2":
        return finite(worstR2) ? { id, label: "Worst channel R²", value: worstR2.toFixed(3), tone: "plain" } : null;
      case "cae.number.compared":
        return comparison ? { id, label: "Samples compared", value: String(comparison.sample_count_compared), tone: "plain" } : null;
      default:
        return null;
    }
  };
  const cockpitNumbers = CAE_NUMBERS.map((n) => cockpitValue(n.id)).filter((n): n is CockpitNumber => n !== null);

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

  const paramInputs = (
    <div className="grid grid-cols-2 gap-2" data-testid="cae-params">
      {Object.keys(params).map((k) => (
        <label key={k} className="block text-xs text-gray-400">
          {k}
          <input type="number" value={params[k]} onChange={(e) => setParams({ ...params, [k]: Number(e.target.value) })} className={INPUT} />
        </label>
      ))}
    </div>
  );

  return (
    <StudioShell
      pageId="cae"
      title="CAE Interoperability"
      subtitle="Bring in an external solver trace, compare it with the C++ kinematics solver (kinematics_core, Newton-Raphson) on the double-wishbone corner, export a deck"
      methodLabel="External data"
      status={
        dataset
          ? { label: finite(sampleCount) ? `${sampleCount} samples imported` : "Trace imported", tone: "ok" }
          : { label: importing ? "Importing" : "Nothing imported", tone: "idle" }
      }
      numbers={cockpitNumbers}
      primaryAction={{ label: importing ? "Importing..." : "Import trace", onClick: runImport, loading: importing }}
      secondaryActions={
        <>
          <LinkButton href="/investigate">Investigation</LinkButton>
          <LinkButton href="/experiment">Experiment builder</LinkButton>
        </>
      }
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      inventory={CAE_INVENTORY}
      leftCards={
        <>
          <VerdictRail
            status={dataset ? "COMPLETED" : "NOT_RUN"}
            statusLabel={dataset ? "Trace imported" : importing ? "Importing" : "Nothing imported"}
            solverVersion={comparison?.native_identity?.solver ?? null}
            heroes={[
              ...(dataset ? [{ label: "Origin", value: dataset.identity?.origin ?? "not reported" }] : []),
              ...(dataset ? [{ label: "External", value: dataset.identity?.is_external ? "yes" : "no" }] : []),
            ]}
          />
          <StudioCard title="Source" testId="cae-source">
            <div className="space-y-2 text-xs">
              <label className="block text-gray-400">
                Tool
                <input type="text" value={sourceTool} onChange={(e) => setSourceTool(e.target.value)} className={INPUT} />
              </label>
              <label className="block text-gray-400">
                Version
                <input type="text" value={version} onChange={(e) => setVersion(e.target.value)} className={INPUT} />
              </label>
              <label className="block text-gray-400">
                Solver
                <input type="text" value={solver} onChange={(e) => setSolver(e.target.value)} className={INPUT} />
              </label>
            </div>
          </StudioCard>
          <StudioCard title="Setup parameters sent with the import" testId="cae-baseline-params">
            <p className="mb-1 text-xs text-gray-400">Model baseline values. They are the setup the import is normalised against, not a result.</p>
            {paramInputs}
          </StudioCard>
        </>
      }
      numbersColumn={{
        rows: [
          ...(finite(sampleCount) ? [{ label: "Samples", value: String(sampleCount) }] : []),
          ...(dataset?.channels_present?.length ? [{ label: "Channels", value: String(dataset.channels_present.length) }] : []),
          ...(finite(dtMean) ? [{ label: "Mean dt", value: dtMean.toFixed(4), unit: "s" }] : []),
          ...(finite(duration) ? [{ label: "Span", value: duration.toFixed(2), unit: "s" }] : []),
          ...(comparison ? [{ label: "Samples compared", value: String(comparison.sample_count_compared) }] : []),
          ...(finite(worstR2) ? [{ label: "Worst R²", value: worstR2.toFixed(3) }] : []),
        ].filter((r) => r.value !== ""),
        allInputs: (
          <div className="space-y-2 text-xs" data-testid="cae-inputs">
            <label className="block text-gray-400">
              Trace CSV
              <textarea value={csvTrace} onChange={(e) => setCsvTrace(e.target.value)} rows={6} className={`${INPUT} font-mono`} />
            </label>
            <button
              type="button"
              onClick={() => setCsvTrace(SAMPLE_TRACE_CSV)}
              className={BTN}
            >
              Reset to the sample trace
            </button>
            <button type="button" onClick={runImport} disabled={importing} className={`${BTN_PRIMARY} w-full`}>
              {importing ? "Importing..." : "Import trace"}
            </button>
          </div>
        ),
      }}
      footer={{
        build: comparison?.native_identity?.model_version ?? "External CAE ingest",
        runAt: dataset?.identity?.ingested_at ?? null,
        acceptance: dataset ? (dataset.identity?.is_external ? "EXTERNAL_CAE" : null) : null,
      }}
    >
      <div className="flex flex-col gap-3">
        {importError ? (
          <Callout tone="bad" title="Import failed" role="alert" testId="cae-import-error">
            {importError}
          </Callout>
        ) : null}
        {compareError ? (
          <Callout tone="bad" title="Solver comparison failed" role="alert" testId="cae-compare-error">
            {compareError}
          </Callout>
        ) : null}

        <div className="rounded border border-hairline bg-panel">
          <div className="space-y-3 p-2">
            {frame(
              "cae.panel.import",
              "cae-panel-import",
              "Import an external CAE trace",
              <div className="space-y-2">
                <p className="text-xs text-gray-400">
                  Paste a trace from another solver, or use the sample below to try the flow. The sample is synthetic and labelled as such; it is not one of your runs.
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  <button type="button" onClick={runImport} disabled={importing} className={BTN_PRIMARY}>
                    <Play size={12} /> {importing ? "Importing..." : "Import trace"}
                  </button>
                  <Tag tone="plain">Sample trace loaded by default</Tag>
                </div>
                {dataset ? (
                  <div className="grid gap-2 md:grid-cols-2">
                    <Group title="Normalised identity">
                      <div className="space-y-1 text-xs">
                        {[
                          ["Tool", `${dataset.identity?.source_tool ?? "not reported"} ${dataset.identity?.version ?? ""}`.trim()],
                          ["Solver", dataset.identity?.solver ?? "not reported"],
                          ["Origin", dataset.identity?.origin ?? "not reported"],
                          ["External", dataset.identity?.is_external ? "yes, never passed off as native" : "no"],
                        ].map(([k, v]) => (
                          <div key={k} className="flex flex-wrap items-baseline justify-between gap-x-2 break-words">
                            <span className="text-gray-500">{k}</span>
                            <span className="font-mono text-gray-100">{v}</span>
                          </div>
                        ))}
                      </div>
                    </Group>
                    <Group title="Channels">
                      <div className="flex w-full min-w-0 flex-col gap-2">
                        <div className="flex flex-wrap gap-1.5">
                          {(dataset.channels_present ?? []).map((c) => (
                            <Tag key={c} tone="lime">
                              {c}
                            </Tag>
                          ))}
                        </div>
                        <div className="w-full min-w-0 overflow-hidden">
                          <span className="font-mono text-xs text-gray-400">Artifact hash </span>
                          <span
                            className="font-mono text-xs text-gray-400"
                            title={dataset.identity?.artifact_hash ?? "not reported"}
                          >
                            {dataset.identity?.artifact_hash
                              ? `${dataset.identity.artifact_hash.slice(0, 12)}...`
                              : "not reported"}
                          </span>
                        </div>
                        {dataset.tire_load_provenance === "DERIVED_STATIC_LOAD" ? (
                          <Callout
                            tone="note"
                            title="Tire load is not a measurement"
                            testId="cae-tire-load-derived"
                          >
                            This file carried no tire load column. Every sample shows the static load
                            computed from the sprung and unsprung masses, so treat it as a placeholder,
                            not as your car&apos;s measured force.
                          </Callout>
                        ) : null}
                        {(dataset.notes ?? [])
                          // The warning above already says this in full; the note is for API readers.
                          .filter(
                            (note) =>
                              !(
                                dataset.tire_load_provenance === "DERIVED_STATIC_LOAD" &&
                                note.startsWith("Tire load was not in this file")
                              )
                          )
                          .map((note) => (
                            <p key={note} className="text-xs text-gray-400">
                              {note}
                            </p>
                          ))}
                      </div>
                    </Group>
                  </div>
                ) : (
                  <p className="text-xs text-gray-400">Nothing imported yet. The page will show the sample count, channels and artifact hash once a trace is in.</p>
                )}
              </div>
            )}

            {frame(
              "cae.panel.compare",
              "cae-panel-compare",
              "Solver comparison",
              <div className="space-y-2">
                <div className="flex flex-wrap items-center gap-2">
                  <button type="button" onClick={runCompare} disabled={comparing} className={BTN_PRIMARY}>
                    <Play size={12} /> {comparing ? "Comparing..." : "Compare against the C++ kinematics solver"}
                  </button>
                  <span className="text-xs text-gray-500">Uses the imported trace and the setup parameters on the left.</span>
                </div>
                {comparison ? (
                  <div className="space-y-2">
                    <Group title="Channel agreement" aside={<span className="text-xs text-gray-500">{comparison.sample_count_compared} samples compared</span>}>
                      <div className="space-y-1.5">
                        {Object.entries(comparison.channel_metrics ?? {}).map(([ch, m]) => (
                          <div key={ch} className="rounded border border-hairline bg-panel p-2">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="text-xs font-semibold text-gray-200">{ch}</span>
                              <Tag tone={m.agreement_status === "STRONG_CORRELATION" ? "lime" : m.agreement_status === "MODERATE_CORRELATION" ? "plain" : "bad"}>
                                {m.agreement_status.replace(/_/g, " ").toLowerCase()}
                              </Tag>
                            </div>
                            <div className="font-mono text-xs text-gray-400">
                              R² {finite(m.r_squared) ? m.r_squared.toFixed(3) : "not reported"} · RMS residual{" "}
                              {finite(m.rms_residual) ? m.rms_residual.toFixed(3) : "not reported"} · max error{" "}
                              {finite(m.max_absolute_error) ? m.max_absolute_error.toFixed(3) : "not reported"}
                            </div>
                          </div>
                        ))}
                      </div>
                    </Group>
                    <Group title="What the comparison says">
                      <p className="text-xs leading-relaxed text-gray-300">{comparison.engineering_interpretation}</p>
                      {comparison.boundary_notes ? <p className="mt-1 text-xs leading-relaxed text-gray-400">{comparison.boundary_notes}</p> : null}
                    </Group>
                  </div>
                ) : (
                  <p className="text-xs text-gray-400">No comparison yet. Run one to see per-channel agreement against the C++ kinematics solver (kinematics_core, Newton-Raphson) on the double-wishbone corner. The strut corner is not exposed yet, so this comparison covers the double-wishbone corner only.</p>
                )}
              </div>
            )}

            {frame(
              "cae.panel.export",
              "cae-panel-export",
              "Parameter deck export",
              <PlanGate required="ENTERPRISE" feature="CAE parameter deck export">
                <div className="space-y-2">
                  <div className="flex flex-wrap gap-1.5">
                    {(["adams_adm", "adams_cmd", "adams_py", "matlab_m"] as const).map((f) => (
                      <button key={f} type="button" onClick={() => runExport(f)} disabled={exporting} className={BTN}>
                        <Download size={11} /> {f}
                      </button>
                    ))}
                  </div>
                  {exportError ? (
                    <Callout tone="bad" title="Export failed" role="alert" testId="cae-export-error">
                      {exportError}
                    </Callout>
                  ) : null}
                  {deck ? (
                    <div className="space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-mono text-xs text-gray-200">{deck.filename}</span>
                        <div className="flex items-center gap-2">
                          <Tag tone={deck.syntax_validated ? "lime" : "bad"}>{deck.syntax_validated ? "syntax validated" : "syntax not validated"}</Tag>
                          <button
                            type="button"
                            onClick={() => {
                              navigator.clipboard?.writeText(deck.code);
                              setCopied(true);
                              setTimeout(() => setCopied(false), 2000);
                            }}
                            className={BTN}
                          >
                            <Copy size={11} /> {copied ? "Copied" : "Copy"}
                          </button>
                        </div>
                      </div>
                      {deck.notes ? <p className="text-xs text-gray-400">{deck.notes}</p> : null}
                      <pre className="max-h-64 overflow-auto rounded border border-hairline bg-panel p-2 font-mono text-xs text-gray-200">{deck.code}</pre>
                    </div>
                  ) : (
                    <p className="text-xs text-gray-400">No deck exported yet. Pick a format to render one from the setup parameters.</p>
                  )}
                </div>
              </PlanGate>
            )}
          </div>
          <PanelChips panels={CAE_PANELS} activeId={activePanel} pinned={layers.pinned} onShow={showPanel} onPin={layers.pin} variant="in-card" />
        </div>
      </div>
    </StudioShell>
  );
}

export default function CaePage() {
  return <CaeContent />;
}
