"use client";

import { useMemo, useState } from "react";
import { apiJson } from "../../lib/api";
import Plot from "../../components/sim/Plot";
import ChartCard from "../../components/charts/ChartCard";
import { INK, LIME, limeLayout } from "../../lib/chartTheme";
import StudioShell, { CockpitNumber } from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import VerdictRail from "../../components/v2/VerdictRail";
import PanelChips from "../../components/studio/PanelChips";
import { DataTable, FormField, SecondaryButton, fieldClass } from "../../components/studio/analysis/FormField";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { TIRE_LOAD_INVENTORY, TIRE_LOAD_PANELS } from "../../components/studio/inventories-setup-analysis";
import { panelClassName, panelVisibility } from "../../components/studio/viewMode";
import { EMPTY_TIRE, parseTire, SAMPLE_TIRE, TIRE_KINDS, type TireForm, type TireResult } from "../../lib/tireModel";

const box = fieldClass;
const nf = (v: number, d: number) => new Intl.NumberFormat("en-US", { maximumFractionDigits: d, minimumFractionDigits: d }).format(v);

export default function TireLoadPage() {
  const [form, setForm] = useState<TireForm>(EMPTY_TIRE);
  const [isSample, setIsSample] = useState(false);
  const [curve, setCurve] = useState<{ fz_n: number; mu: number }[] | null>(null);
  const [staticLoad, setStaticLoad] = useState(0);
  const [res, setRes] = useState<TireResult | null>(null);
  const [resSample, setResSample] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [ranAt, setRanAt] = useState<string | null>(null);
  const [req, setReq] = useState<{ staticLoad: number; points: number; fzMin: number; fzMax: number; transfers: number } | null>(null);
  const layers = useStudioLayers("tire-load");
  const [activePanel, setActivePanel] = useState(TIRE_LOAD_PANELS[0].id);

  const edit = (patch: Partial<TireForm>) => { setForm((f) => ({ ...f, ...patch })); setIsSample(false); };

  async function run() {
    setErr(null); setBusy(true);
    try {
      const { curve: c, request } = parseTire(form);
      const out = await apiJson<TireResult>("/api/v1/apexsim/tire-load-sensitivity", { method: "POST", body: JSON.stringify(request) });
      setCurve(c); setStaticLoad(request.static_wheel_load_n); setRes(out); setResSample(isSample);
      setReq({ staticLoad: request.static_wheel_load_n, points: c.length, fzMin: c[0].fz_n, fzMax: c[c.length - 1].fz_n, transfers: request.load_transfers_n.length });
      setRanAt(new Date().toISOString().slice(0, 19).replace("T", " ") + " UTC");
    } catch (e) {
      setRes(null); setCurve(null); setReq(null); setRanAt(null);
      setErr(e instanceof Error ? e.message : "The curve could not be evaluated.");
    } finally { setBusy(false); }
  }

  const ok = useMemo(() => (res?.rows ?? []).filter((r) => r.status === "OK"), [res]);
  const bad = useMemo(() => (res?.rows ?? []).filter((r) => r.status !== "OK"), [res]);

  const muPlot = useMemo(() => {
    if (!curve || !res) return null;
    const pts = ok.flatMap((r) => [
      { fz: staticLoad - r.load_transfer_n, mu: r.inner_mu as number },
      { fz: staticLoad + r.load_transfer_n, mu: r.outer_mu as number },
    ]);
    return {
      data: [
        { x: curve.map((p) => p.fz_n), y: curve.map((p) => p.mu), type: "scatter", mode: "lines+markers", name: "Your curve", line: { color: LIME }, marker: { size: 5 }, hovertemplate: "%{x} N: mu %{y:.3f}<extra>curve</extra>" },
        { x: pts.map((p) => p.fz), y: pts.map((p) => p.mu), type: "scatter", mode: "markers", name: "Inner and outer wheel", marker: { color: INK, size: 7 }, hovertemplate: "%{x:.0f} N: mu %{y:.3f}<extra>wheel</extra>" },
      ],
      layout: limeLayout("Friction coefficient over wheel load", "Wheel load (N)", "mu"),
    };
  }, [curve, res, ok, staticLoad]);

  const lossPlot = useMemo(() => {
    if (ok.length === 0) return null;
    return {
      data: [{ x: ok.map((r) => r.load_transfer_n), y: ok.map((r) => r.capacity_loss_pct), type: "scatter", mode: "lines+markers", name: "Axle grip lost", line: { color: LIME }, fill: "tozeroy", fillcolor: "rgba(200,240,75,0.14)", hovertemplate: "%{x} N transferred: %{y:.2f}% lost<extra></extra>" }],
      layout: limeLayout("Axle grip lost to load transfer", "Load transferred between the two wheels (N)", "Grip lost vs a load-insensitive tyre (%)", { yaxis: { title: { text: "Grip lost vs a load-insensitive tyre (%)" }, rangemode: "tozero", gridcolor: "rgba(255,255,255,0.07)" } }),
    };
  }, [ok]);

  const solved = Boolean(res && res.status === "OK" && muPlot);
  const worst = ok.length ? Math.max(...ok.map((r) => r.capacity_loss_pct as number)) : null;
  const lowestMu = ok.length ? Math.min(...ok.flatMap((r) => [r.inner_mu as number, r.outer_mu as number])) : null;
  const numbers: CockpitNumber[] = solved && req && worst !== null && lowestMu !== null ? [
    { id: "tire-load.number.static_load", label: "Static load per wheel", value: nf(req.staticLoad, 0), unit: "N" },
    { id: "tire-load.number.worst_loss", label: "Worst axle grip lost", value: nf(worst, 2), unit: "%" },
    { id: "tire-load.number.transfers_computed", label: "Transfers computed", value: `${ok.length} of ${res?.rows.length ?? 0}`, tone: "ok" },
    { id: "tire-load.number.lowest_mu", label: "Lowest wheel friction", value: nf(lowestMu, 3), unit: "mu" },
  ] : [];

  const visibility = panelVisibility(layers.mode, TIRE_LOAD_PANELS, layers.pinned, activePanel);
  const showPanel = (id: string) => {
    setActivePanel(id);
    if (layers.mode === "full" && typeof document !== "undefined") document.getElementById(`panel-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const rows = res && req ? [
    { label: "Curve source", value: res.label },
    { label: "Curve points", value: String(req.points) },
    { label: "Curve load range", value: `${nf(req.fzMin, 0)} to ${nf(req.fzMax, 0)}`, unit: "N" },
    { label: "Static load per wheel", value: nf(req.staticLoad, 0), unit: "N" },
    ...(res.static_mu !== undefined ? [{ label: "Friction at static load", value: nf(res.static_mu, 3), unit: "mu" }] : []),
    { label: "Transfers requested", value: String(req.transfers) },
  ] : [];

  const verdictBody = err ? (
    <p role="alert" className="break-words text-xs text-fault">{err}</p>
  ) : res && res.status !== "OK" ? (
    <p role="status" className="text-xs text-gray-300">The static load is outside your curve, so nothing is computed. Extend the curve or change the load. Nothing was extrapolated.</p>
  ) : solved && res ? (
    <p className="text-xs leading-relaxed text-gray-300">{res.lap_time_effect ? `${res.lap_time_effect}.` : ""} {res.model}</p>
  ) : (
    <p className="text-xs leading-relaxed text-gray-400">Not run. Enter a mu over load curve, the static load on each wheel and the transfers to test, then plot. Loads outside your curve are refused, not extended, and no lap time is derived.</p>
  );

  return (
    <StudioShell
      pageId="tire-load"
      title="Tyre load sensitivity"
      subtitle="How much grip load transfer costs an axle"
      methodLabel="Your mu over load curve"
      status={{ label: busy ? "Working" : res ? (res.status === "OK" ? "Computed" : "Out of curve") : err ? "Failed" : "Not run", tone: busy ? "idle" : res ? (res.status === "OK" ? "ok" : "idle") : err ? "bad" : "idle" }}
      numbers={numbers}
      primaryAction={{ label: "Plot sensitivity", onClick: run, loading: busy }}
      secondaryActions={<SecondaryButton onClick={() => { setForm(SAMPLE_TIRE); setIsSample(true); }}>Load illustrative sample</SecondaryButton>}
      onReset={() => { setForm(EMPTY_TIRE); setIsSample(false); setRes(null); setCurve(null); setReq(null); setErr(null); setRanAt(null); }}
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      leftCards={
        <>
          <VerdictRail
            status={busy ? "RUNNING" : err ? "FAILED" : res ? res.status : "NOT_RUN"}
            statusLabel={busy ? "Working" : err ? "Failed" : res ? (res.status === "OK" ? "Computed" : "Out of curve") : "Not run"}
            heroes={[]}
            solverVersion="tyre-load-sensitivity service"
          >
            <div data-testid="tire-load-verdict" className="break-words">{verdictBody}</div>
          </VerdictRail>
          <StudioCard title="Test conditions" testId="tire-load-test-conditions">
            <dl className="space-y-1 text-xs">
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Source kind</dt><dd className="font-mono text-gray-100">{form.kind}</dd></div>
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Data</dt><dd className="font-mono text-gray-100">{res ? (resSample ? "sample, not a tyre" : "your data") : "none yet"}</dd></div>
            </dl>
          </StudioCard>
        </>
      }
      cockpitEmpty="No numbers yet. Plot the sensitivity to fill the cockpit."
      numbersColumn={res && req ? { rows } : undefined}
      footer={{ build: "tyre-load-sensitivity service", runAt: ranAt, acceptance: null }}
      inventory={TIRE_LOAD_INVENTORY}
    >
      <div className="flex flex-col gap-3">
        <StudioCard title="Curve and transfers" testId="tire-load-inputs">
          <div className="grid gap-3 md:grid-cols-3">
            <FormField label="Curve source" className="md:col-span-2">
              <input aria-label="Curve source" className={box} value={form.source} onChange={(e) => edit({ source: e.target.value })} />
            </FormField>
            <FormField label="Source kind">
              <select aria-label="Curve source kind" className={box} value={form.kind} onChange={(e) => edit({ kind: e.target.value })}>{TIRE_KINDS.map((k) => <option key={k}>{k}</option>)}</select>
            </FormField>
            <FormField label="Curve (one line per point: load N, mu)">
              <textarea aria-label="Tyre curve" rows={6} className={box} value={form.curve} onChange={(e) => edit({ curve: e.target.value })} />
            </FormField>
            <FormField label="Static load per wheel (N)">
              <input aria-label="Static wheel load" className={box} value={form.staticLoad} onChange={(e) => edit({ staticLoad: e.target.value })} />
            </FormField>
            <FormField label="Load transfers to test (N)">
              <input aria-label="Load transfers" className={box} value={form.transfers} onChange={(e) => edit({ transfers: e.target.value })} />
            </FormField>
          </div>
          <p className="mt-2 text-xs text-gray-500">The sample is a made-up curve to show the screen, labelled as such on every chart.</p>
        </StudioCard>

        {solved && res && muPlot ? (
          <StudioCard title="Results" bodyClassName="p-0" testId="tire-load-results">
            <div className="space-y-3 p-2" aria-live="polite">
              <section id="panel-tire-load.panel.friction" data-testid="tire-load-panel-friction" className={panelClassName(visibility, "tire-load.panel.friction")}>
                <ChartCard title="Friction over load" dataLabel={res.label} sample={resSample} caption="Lime line is your curve. White points are the inner and outer wheel at each transfer you asked for.">
                  <Plot data={muPlot.data as never} layout={muPlot.layout} style={{ width: "100%", height: 340 }} useResizeHandler config={{ displayModeBar: false, responsive: true }} />
                </ChartCard>
              </section>
              {lossPlot ? (
                <section id="panel-tire-load.panel.loss" data-testid="tire-load-panel-loss" className={panelClassName(visibility, "tire-load.panel.loss")}>
                  <ChartCard title="Axle grip lost" dataLabel={res.label} sample={resSample} caption={`Compared with the same axle on a tyre whose mu does not change with load. ${res.axle_note ?? ""}.`}>
                    <Plot data={lossPlot.data as never} layout={lossPlot.layout} style={{ width: "100%", height: 340 }} useResizeHandler config={{ displayModeBar: false, responsive: true }} />
                  </ChartCard>
                </section>
              ) : null}
              <section id="panel-tire-load.panel.table" data-testid="tire-load-panel-table" className={panelClassName(visibility, "tire-load.panel.table")}>
                <DataTable
                  head={["Transfer (N)", "Inner mu", "Outer mu", "Axle grip (N)", "Lost (%)"]}
                  rows={ok.map((r) => [r.load_transfer_n, r.inner_mu?.toFixed(3), r.outer_mu?.toFixed(3), r.axle_capacity_n?.toFixed(0), r.capacity_loss_pct?.toFixed(2)])}
                />
              </section>
              {bad.length > 0 && (
                <div role="status" className="px-1 text-xs text-gray-300">
                  Not computed: {bad.map((r) => `${r.load_transfer_n} N (${r.status === "OUT_OF_CURVE" ? "a wheel would leave your curve" : "transfer must be at least 0 and below the static load"})`).join("; ")}.
                </div>
              )}
            </div>
            <PanelChips panels={TIRE_LOAD_PANELS} activeId={activePanel} pinned={layers.pinned} onShow={showPanel} onPin={layers.pin} variant="in-card" />
          </StudioCard>
        ) : null}
      </div>
    </StudioShell>
  );
}
