"use client";

import { useMemo, useState } from "react";
import { apiJson } from "../../lib/api";
import Plot from "../../components/sim/Plot";
import ChartCard from "../../components/charts/ChartCard";
import { FAULT, GRID, INK, LIME, LIME_FILL, MUTED, limeLayout } from "../../lib/chartTheme";
import { buildRequest, cumulative, EMPTY_FORM, KINDS, mmss, SAMPLE_FORM, type Compound, type StintForm, type StintResult } from "../../lib/stintModel";

const box = "w-full rounded-lg bg-black/40 border border-white/10 p-2 text-sm font-mono text-gray-200";
const lbl = "text-xs font-bold uppercase tracking-wider text-zinc-400";
const LINE_COLORS = [LIME, INK, MUTED, "#57C8DC"];

export default function StintPage() {
  const [form, setForm] = useState<StintForm>(EMPTY_FORM);
  const [isSample, setIsSample] = useState(false);
  const [result, setResult] = useState<StintResult | null>(null);
  const [resultSample, setResultSample] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [lap, setLap] = useState(1);

  const edit = (patch: Partial<StintForm>) => { setForm((f) => ({ ...f, ...patch })); setIsSample(false); };
  const editCompound = (i: number, patch: Partial<Compound>) => {
    setForm((f) => ({ ...f, compounds: f.compounds.map((c, k) => (k === i ? { ...c, ...patch } : c)) }));
    setIsSample(false);
  };

  async function run() {
    setErr(null); setBusy(true);
    try {
      const res = await apiJson<StintResult>("/api/v1/apexsim/stint-plan", { method: "POST", body: JSON.stringify(buildRequest(form)) });
      setResult(res); setResultSample(isSample); setLap(1);
    } catch (e) {
      setResult(null);
      setErr(e instanceof Error ? e.message : "The stint plan could not be built.");
    } finally { setBusy(false); }
  }

  const nLaps = result?.curves[0]?.laps.length ?? 0;
  const stop = result?.best_one_stop.stop_after_lap ?? null;

  const lapPlot = useMemo(() => {
    if (!result) return null;
    const data: Record<string, unknown>[] = [];
    result.curves.forEach((c, i) => {
      const x = c.laps.map((r) => r.lap);
      const col = LINE_COLORS[i % LINE_COLORS.length];
      if (c.laps[0]?.lap_s_low !== undefined) {
        data.push({ x: [...x, ...[...x].reverse()], y: [...c.laps.map((r) => r.lap_s_high), ...[...c.laps].reverse().map((r) => r.lap_s_low)], fill: "toself", fillcolor: i === 0 ? LIME_FILL : "rgba(255,255,255,0.05)", line: { width: 0 }, hoverinfo: "skip", showlegend: false, type: "scatter", mode: "lines" });
      }
      data.push({ x, y: c.laps.map((r) => r.lap_s), name: c.compound, type: "scatter", mode: "lines", line: { color: col, width: 2.5 }, hovertemplate: "lap %{x}: %{y:.3f} s<extra>" + c.compound + "</extra>" });
    });
    const first = result.curves[0];
    data.push({ x: first.laps.map((r) => r.lap), y: first.laps.map((r) => r.fuel_kg), name: "Fuel (kg)", yaxis: "y2", type: "scatter", mode: "lines", line: { color: MUTED, width: 1, dash: "dot" }, hovertemplate: "fuel %{y:.1f} kg<extra></extra>" });
    const shapes: Record<string, unknown>[] = [{ type: "line", x0: lap, x1: lap, yref: "paper", y0: 0, y1: 1, line: { color: "#FFFFFF", width: 1 } }];
    if (stop) shapes.push({ type: "line", x0: stop + 0.5, x1: stop + 0.5, yref: "paper", y0: 0, y1: 1, line: { color: FAULT, width: 1.5, dash: "dash" } });
    return { data, layout: limeLayout("Lap time by lap", "Lap", "Lap time (s)", { shapes, yaxis2: { overlaying: "y", side: "right", title: { text: "Fuel (kg)" }, showgrid: false, gridcolor: GRID }, margin: { l: 58, r: 58, t: 44, b: 60 } }) };
  }, [result, lap, stop]);

  const cumPlot = useMemo(() => {
    if (!result) return null;
    const base = cumulative(result.curves[0]);
    const data = result.curves.map((c, i) => {
      const t = cumulative(c);
      return { x: c.laps.map((r) => r.lap), y: t.map((v, k) => v - base[k]), name: i === 0 ? `${c.compound} (reference)` : `${c.compound} vs ${result.curves[0].compound}`, type: "scatter", mode: "lines", line: { color: LINE_COLORS[i % LINE_COLORS.length], width: 2.5 } };
    });
    return { data, layout: limeLayout("Race time gap to the first compound, no stop", "Lap", "Cumulative gap (s)") };
  }, [result]);

  const at = result?.curves.map((c) => c.laps[Math.min(lap, c.laps.length) - 1]);
  const o = result?.best_one_stop;

  return (
    <main id="main-content" className="p-4 md:p-8 overflow-y-auto h-full space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold text-white">Stint and fuel</h1>
        <p className="text-sm text-zinc-400 max-w-3xl">Lap time lap by lap from the fuel burn and tire wear you supply, and whether one stop beats none. Every rate is yours and carries its source. Nothing here is estimated for you.</p>
      </header>

      <section className="grid md:grid-cols-3 gap-3">
        {([["Laps", "laps"], ["Base lap (s)", "baseLap"], ["Start fuel (kg)", "startFuel"], ["Burn per lap (kg)", "burn"], ["Fuel effect (s per kg)", "fuelSPerKg"], ["Pit loss (s)", "pitLoss"]] as [string, keyof StintForm][]).map(([t, k]) => (
          <label key={k} className="space-y-1 block"><span className={lbl}>{t}</span>
            <input aria-label={t} inputMode="decimal" className={box} value={form[k] as string} onChange={(e) => edit({ [k]: e.target.value } as Partial<StintForm>)} /></label>
        ))}
        <label className="space-y-1 block md:col-span-2"><span className={lbl}>Fuel rate source</span>
          <input aria-label="Fuel rate source" className={box} value={form.fuelSource} onChange={(e) => edit({ fuelSource: e.target.value })} /></label>
        <label className="space-y-1 block"><span className={lbl}>Source kind</span>
          <select aria-label="Fuel source kind" className={box} value={form.fuelKind} onChange={(e) => edit({ fuelKind: e.target.value })}>{KINDS.map((k) => <option key={k}>{k}</option>)}</select></label>
      </section>

      <section className="space-y-2">
        <div className={lbl}>Compounds (wear in seconds per lap, optional low and high for a band)</div>
        {form.compounds.map((c, i) => (
          <div key={i} className="grid grid-cols-2 md:grid-cols-7 gap-2 p-2 rounded-lg border border-white/10">
            <input aria-label={`Compound ${i + 1} name`} placeholder="Name" className={box} value={c.name} onChange={(e) => editCompound(i, { name: e.target.value })} />
            <input aria-label={`Compound ${i + 1} wear`} placeholder="Wear s/lap" inputMode="decimal" className={box} value={c.deg} onChange={(e) => editCompound(i, { deg: e.target.value })} />
            <input aria-label={`Compound ${i + 1} low`} placeholder="Low" inputMode="decimal" className={box} value={c.low} onChange={(e) => editCompound(i, { low: e.target.value })} />
            <input aria-label={`Compound ${i + 1} high`} placeholder="High" inputMode="decimal" className={box} value={c.high} onChange={(e) => editCompound(i, { high: e.target.value })} />
            <input aria-label={`Compound ${i + 1} source`} placeholder="Source" className={`${box} md:col-span-2`} value={c.source} onChange={(e) => editCompound(i, { source: e.target.value })} />
            <select aria-label={`Compound ${i + 1} source kind`} className={box} value={c.kind} onChange={(e) => editCompound(i, { kind: e.target.value })}>{KINDS.map((k) => <option key={k}>{k}</option>)}</select>
          </div>
        ))}
        <div className="flex gap-2">
          {form.compounds.length < 4 && <button type="button" onClick={() => edit({ compounds: [...form.compounds, { name: "", deg: "", low: "", high: "", source: "", kind: "USER_SUPPLIED" }] })} className="px-3 py-1.5 rounded-lg border border-white/15 text-sm text-gray-200">Add compound</button>}
          {form.compounds.length > 1 && <button type="button" onClick={() => edit({ compounds: form.compounds.slice(0, -1) })} className="px-3 py-1.5 rounded-lg border border-white/15 text-sm text-gray-200">Remove last</button>}
        </div>
      </section>

      <div className="flex flex-wrap gap-2 items-center">
        <button onClick={run} disabled={busy} className="px-4 py-2 rounded-lg bg-signal text-carbon font-bold text-sm disabled:opacity-50">{busy ? "Working" : "Build stint plan"}</button>
        <button type="button" onClick={() => { setForm(SAMPLE_FORM); setIsSample(true); }} className="px-4 py-2 rounded-lg border border-white/15 text-sm text-gray-200">Load illustrative sample</button>
        <span className="text-xs text-zinc-500">The sample is made-up round numbers to show the screen. It is marked as such on every chart.</span>
      </div>
      {err && <div role="alert" className="text-sm text-rose-400">{err}</div>}

      {result && o && lapPlot && cumPlot && (
        <section className="space-y-5" aria-live="polite">
          <div className="grid md:grid-cols-3 gap-3">
            <div className="p-4 rounded-xl border border-white/10"><div className={lbl}>Best without a stop</div><div className="text-white text-lg font-semibold font-mono">{mmss(result.best_no_stop.total_s)}</div><div className="text-xs text-zinc-400">{result.best_no_stop.compound}</div></div>
            <div className="p-4 rounded-xl border border-white/10"><div className={lbl}>Best one stop</div><div className="text-white text-lg font-semibold font-mono">{mmss(o.total_s)}</div><div className="text-xs text-zinc-400">{o.first_compound} to {o.second_compound}, stop after lap {o.stop_after_lap}</div></div>
            <div className={"p-4 rounded-xl border " + (o.stops_worth_it ? "border-signal/50 bg-signal/5" : "border-white/10")}><div className={lbl}>Verdict</div>
              <div className="text-white text-lg font-semibold">{o.stops_worth_it ? `Stopping gains ${o.gain_vs_best_no_stop_s.toFixed(2)} s` : "A stop does not pay"}</div>
              <div className="text-xs text-zinc-400">{o.stops_worth_it ? "on the rates you entered" : `it costs ${Math.abs(o.gain_vs_best_no_stop_s).toFixed(2)} s on the rates you entered`}</div></div>
          </div>

          <ChartCard title="Lap time by lap" dataLabel={`${result.fuel_label}; compounds: ${result.curves.map((c) => c.label).join(" | ")}`} sample={resultSample}
            caption="Bands show your low and high wear. The red dashed line is the best one-stop lap. Fuel burns off, so lap time falls while wear pushes it up.">
            <Plot data={lapPlot.data as never} layout={lapPlot.layout} style={{ width: "100%", height: 340 }} useResizeHandler />
            <div className="flex items-center gap-3 text-xs text-zinc-300">
              <label htmlFor="lapscrub" className={lbl}>Inspect lap</label>
              <input id="lapscrub" type="range" min={1} max={nLaps} value={lap} onChange={(e) => setLap(Number(e.target.value))} className="flex-1 accent-[#C8F04B]" />
              <span className="font-mono">{lap}</span>
            </div>
            <div className="text-xs font-mono text-zinc-300 flex flex-wrap gap-x-5">
              {result.curves.map((c, i) => <span key={c.compound}>{c.compound}: {at?.[i]?.lap_s.toFixed(3)} s</span>)}
              <span>fuel {at?.[0]?.fuel_kg.toFixed(1)} kg</span>
            </div>
          </ChartCard>

          {result.curves.length > 1 && (
            <ChartCard title="Gap between compounds over the race" dataLabel="running sum of the lap times above" sample={resultSample}
              caption="Below zero means that compound is ahead of the first one at that lap. Where the lines cross is where the wear catches up.">
              <Plot data={cumPlot.data as never} layout={cumPlot.layout} style={{ width: "100%", height: 280 }} useResizeHandler />
            </ChartCard>
          )}
          <p className="text-xs text-zinc-500">{result.note}</p>
        </section>
      )}
    </main>
  );
}
