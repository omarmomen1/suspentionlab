"use client";

import { useMemo, useState } from "react";
import { apiJson } from "../../lib/api";
import Plot from "../../components/sim/Plot";
import ChartCard from "../../components/charts/ChartCard";
import { LIME, MUTED, WARN, limeLayout } from "../../lib/chartTheme";
import { EMPTY_TIRE, parseTire, SAMPLE_TIRE, TIRE_KINDS, type TireForm, type TireResult } from "../../lib/tireModel";

const box = "w-full rounded-lg bg-black/40 border border-white/10 p-2 text-sm font-mono text-gray-200";
const lbl = "text-xs font-bold uppercase tracking-wider text-zinc-400";

export default function TireLoadPage() {
  const [form, setForm] = useState<TireForm>(EMPTY_TIRE);
  const [isSample, setIsSample] = useState(false);
  const [curve, setCurve] = useState<{ fz_n: number; mu: number }[] | null>(null);
  const [staticLoad, setStaticLoad] = useState(0);
  const [res, setRes] = useState<TireResult | null>(null);
  const [resSample, setResSample] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const edit = (patch: Partial<TireForm>) => { setForm((f) => ({ ...f, ...patch })); setIsSample(false); };

  async function run() {
    setErr(null); setBusy(true);
    try {
      const { curve: c, request } = parseTire(form);
      const out = await apiJson<TireResult>("/api/v1/apexsim/tire-load-sensitivity", { method: "POST", body: JSON.stringify(request) });
      setCurve(c); setStaticLoad(request.static_wheel_load_n); setRes(out); setResSample(isSample);
    } catch (e) {
      setRes(null); setCurve(null);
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
        { x: pts.map((p) => p.fz), y: pts.map((p) => p.mu), type: "scatter", mode: "markers", name: "Inner and outer wheel", marker: { color: WARN, size: 7 }, hovertemplate: "%{x:.0f} N: mu %{y:.3f}<extra>wheel</extra>" },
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

  return (
    <main id="main-content" className="p-4 md:p-8 overflow-y-auto h-full space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold text-white">Tyre load sensitivity</h1>
        <p className="text-sm text-zinc-400 max-w-3xl">A tyre gives less grip per newton as load rises, so moving load from one wheel of an axle to the other costs total grip. Enter your own mu over load curve, the static load on each wheel and the transfers you want to test. Loads outside your curve are refused, not extended, and no lap time is derived.</p>
      </header>

      <section className="grid md:grid-cols-3 gap-3">
        <label className="space-y-1 block md:col-span-2"><span className={lbl}>Curve source</span>
          <input aria-label="Curve source" className={box} value={form.source} onChange={(e) => edit({ source: e.target.value })} /></label>
        <label className="space-y-1 block"><span className={lbl}>Source kind</span>
          <select aria-label="Curve source kind" className={box} value={form.kind} onChange={(e) => edit({ kind: e.target.value })}>{TIRE_KINDS.map((k) => <option key={k}>{k}</option>)}</select></label>
        <label className="space-y-1 block"><span className={lbl}>Curve (one line per point: load N, mu)</span>
          <textarea aria-label="Tyre curve" rows={6} className={box} value={form.curve} onChange={(e) => edit({ curve: e.target.value })} /></label>
        <label className="space-y-1 block"><span className={lbl}>Static load per wheel (N)</span>
          <input aria-label="Static wheel load" className={box} value={form.staticLoad} onChange={(e) => edit({ staticLoad: e.target.value })} /></label>
        <label className="space-y-1 block"><span className={lbl}>Load transfers to test (N)</span>
          <input aria-label="Load transfers" className={box} value={form.transfers} onChange={(e) => edit({ transfers: e.target.value })} /></label>
      </section>

      <div className="flex flex-wrap gap-2 items-center">
        <button onClick={run} disabled={busy} className="px-4 py-2 rounded-lg bg-signal text-carbon font-bold text-sm disabled:opacity-50">{busy ? "Working" : "Plot sensitivity"}</button>
        <button type="button" onClick={() => { setForm(SAMPLE_TIRE); setIsSample(true); }} className="px-4 py-2 rounded-lg border border-white/15 text-sm text-gray-200">Load illustrative sample</button>
        <span className="text-xs text-zinc-500">The sample is a made-up curve to show the screen, labelled as such on every chart.</span>
      </div>
      {err && <div role="alert" className="text-sm text-rose-400">{err}</div>}

      {res && res.status !== "OK" && (
        <div role="status" className="text-sm text-zinc-300">The static load is outside your curve, so nothing is computed. Extend the curve or change the load. Nothing was extrapolated.</div>
      )}

      {res && res.status === "OK" && muPlot && (
        <section className="space-y-5" aria-live="polite">
          <div className="grid lg:grid-cols-2 gap-5">
            <ChartCard title="Friction over load" dataLabel={res.label} sample={resSample} caption="Lime line is your curve. Amber points are the inner and outer wheel at each transfer you asked for.">
              <Plot data={muPlot.data as never} layout={muPlot.layout} style={{ width: "100%", height: 360 }} useResizeHandler />
            </ChartCard>
            {lossPlot && (
              <ChartCard title="Axle grip lost" dataLabel={res.label} sample={resSample} caption={`Compared with the same axle on a tyre whose mu does not change with load. ${res.axle_note ?? ""}.`}>
                <Plot data={lossPlot.data as never} layout={lossPlot.layout} style={{ width: "100%", height: 360 }} useResizeHandler />
              </ChartCard>
            )}
          </div>
          <div className="overflow-x-auto">
            <table className="text-sm font-mono w-full max-w-4xl">
              <thead><tr className="text-zinc-400 text-left"><th className="pr-4">Transfer (N)</th><th className="pr-4">Inner mu</th><th className="pr-4">Outer mu</th><th className="pr-4">Axle grip (N)</th><th>Lost (%)</th></tr></thead>
              <tbody>
                {ok.map((r, i) => (
                  <tr key={i} className="text-gray-200"><td className="pr-4">{r.load_transfer_n}</td><td className="pr-4">{r.inner_mu?.toFixed(3)}</td><td className="pr-4">{r.outer_mu?.toFixed(3)}</td><td className="pr-4">{r.axle_capacity_n?.toFixed(0)}</td><td>{r.capacity_loss_pct?.toFixed(2)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
          {bad.length > 0 && (
            <div role="status" className="text-sm text-zinc-300">
              Not computed: {bad.map((r) => `${r.load_transfer_n} N (${r.status === "OUT_OF_CURVE" ? "a wheel would leave your curve" : "transfer must be at least 0 and below the static load"})`).join("; ")}.
            </div>
          )}
          <p className="text-xs" style={{ color: MUTED }}>{res.lap_time_effect}. {res.model}</p>
        </section>
      )}
    </main>
  );
}
