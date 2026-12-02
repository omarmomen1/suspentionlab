"use client";

import { useMemo, useState } from "react";
import { apiJson } from "../../lib/api";
import Plot from "../../components/sim/Plot";
import ChartCard from "../../components/charts/ChartCard";
import StudioShell, { CockpitNumber } from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import VerdictRail from "../../components/v2/VerdictRail";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import PanelDeck, { usePanelDeck } from "../../components/records/PanelDeck";
import { item } from "../../components/records/items";
import { FAULT, GRID, INK, LIME, LIME_FILL, MUTED, limeLayout } from "../../lib/chartTheme";
import { buildRequest, cumulative, EMPTY_FORM, KINDS, mmss, SAMPLE_FORM, type Compound, type StintForm, type StintResult } from "../../lib/stintModel";

const box = "w-full rounded-lg bg-black/40 border border-white/10 p-2 text-sm font-mono text-gray-200";
const lbl = "text-xs font-bold uppercase tracking-wider text-zinc-400";
const PANELS = [
  item("stint.panel.laps", "Lap time by lap", "panel", 2),
  item("stint.panel.gap", "Gap between compounds", "panel", 2),
];
const INVENTORY = [
  item("stint.number.no_stop", "Best without a stop", "number", 1),
  item("stint.number.one_stop", "Best one stop", "number", 1),
  item("stint.number.gain", "Stop gain or cost", "number", 1),
  item("stint.number.stop_lap", "Stop after lap", "number", 1),
  item("stint.control.inputs", "Race inputs: laps, base lap, fuel, pit loss, fuel source", "control", 2),
  item("stint.control.compounds", "Compounds with wear bands and sources", "control", 2),
  item("stint.action.build", "Build stint plan", "action", 1),
  item("stint.action.sample", "Load illustrative sample", "action", 2),
  item("stint.control.scrub", "Inspect lap scrubber", "control", 2),
  ...PANELS,
  item("stint.detail.note", "Service note", "detail", 3),
];
const LINE_COLORS = [LIME, INK, MUTED, "#6B7280"];

export default function StintPage() {
  const [form, setForm] = useState<StintForm>(EMPTY_FORM);
  const [isSample, setIsSample] = useState(false);
  const [result, setResult] = useState<StintResult | null>(null);
  const [resultSample, setResultSample] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [lap, setLap] = useState(1);
  const [runAt, setRunAt] = useState<string | null>(null);

  const edit = (patch: Partial<StintForm>) => { setForm((f) => ({ ...f, ...patch })); setIsSample(false); };
  const editCompound = (i: number, patch: Partial<Compound>) => {
    setForm((f) => ({ ...f, compounds: f.compounds.map((c, k) => (k === i ? { ...c, ...patch } : c)) }));
    setIsSample(false);
  };

  async function run() {
    setErr(null); setBusy(true);
    try {
      const res = await apiJson<StintResult>("/api/v1/apexsim/stint-plan", { method: "POST", body: JSON.stringify(buildRequest(form)) });
      setResult(res); setResultSample(isSample); setLap(1); setRunAt(new Date().toISOString().slice(0, 16).replace("T", " "));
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

  const layers = useStudioLayers("stint");
  const deck = usePanelDeck(layers, PANELS);
  const numbers: CockpitNumber[] = o && result ? [
    { id: "stint.number.no_stop", label: "Best without a stop", value: mmss(result.best_no_stop.total_s) },
    { id: "stint.number.one_stop", label: "Best one stop", value: mmss(o.total_s) },
    { id: "stint.number.gain", label: o.stops_worth_it ? "Stopping gains" : "Stopping costs", value: Math.abs(o.gain_vs_best_no_stop_s).toFixed(2), unit: "s", tone: o.stops_worth_it ? "ok" : "plain" },
    { id: "stint.number.stop_lap", label: "Stop after lap", value: String(o.stop_after_lap) },
  ] : [];

  const filled = (v: string) => v.trim() !== "";
  const rows = [
    ...([["Laps", form.laps, ""], ["Base lap", form.baseLap, "s"], ["Start fuel", form.startFuel, "kg"], ["Burn per lap", form.burn, "kg"], ["Fuel effect", form.fuelSPerKg, "s/kg"], ["Pit loss", form.pitLoss, "s"]] as [string, string, string][])
      .filter(([, v]) => filled(v)).map(([label, value, unit]) => ({ label, value, unit })),
    ...form.compounds.filter((c) => filled(c.name) && filled(c.deg)).map((c) => ({ label: `${c.name} wear`, value: c.deg, unit: "s/lap" })),
  ];

  const inputs = (
    <div className="space-y-4">
      <section className="grid gap-3 md:grid-cols-3">
        {([["Laps", "laps", "Race length in laps"], ["Base lap (s)", "baseLap", "Lap time on an empty tank"], ["Start fuel (kg)", "startFuel", "Fuel at the start"], ["Burn per lap (kg)", "burn", "Fuel used each lap"], ["Fuel effect (s per kg)", "fuelSPerKg", "Lap time cost per kg"], ["Pit loss (s)", "pitLoss", "Time lost in the pits"]] as [string, keyof StintForm, string][]).map(([t, k, hint]) => (
          <label key={k} className="space-y-1 block"><span className={lbl}>{t}</span>
            <input aria-label={t} placeholder={hint} inputMode="decimal" className={box} value={form[k] as string} onChange={(e) => edit({ [k]: e.target.value } as Partial<StintForm>)} /></label>
        ))}
        <label className="space-y-1 block md:col-span-2"><span className={lbl}>Fuel rate source</span>
          <input aria-label="Fuel rate source" placeholder="Where the fuel rate comes from" className={box} value={form.fuelSource} onChange={(e) => edit({ fuelSource: e.target.value })} /></label>
        <label className="space-y-1 block"><span className={lbl}>Source kind</span>
          <select aria-label="Fuel source kind" className={box} value={form.fuelKind} onChange={(e) => edit({ fuelKind: e.target.value })}>{KINDS.map((k) => <option key={k}>{k}</option>)}</select></label>
      </section>
      <section className="space-y-2">
        <div className={lbl}>Compounds (wear in seconds per lap, optional low and high for a band)</div>
        {form.compounds.map((c, i) => (
          <div key={i} className="grid grid-cols-2 gap-2 rounded border border-hairline p-2 md:grid-cols-7">
            <input aria-label={`Compound ${i + 1} name`} placeholder="Name" className={box} value={c.name} onChange={(e) => editCompound(i, { name: e.target.value })} />
            <input aria-label={`Compound ${i + 1} wear`} placeholder="Wear s/lap" inputMode="decimal" className={box} value={c.deg} onChange={(e) => editCompound(i, { deg: e.target.value })} />
            <input aria-label={`Compound ${i + 1} low`} placeholder="Low" inputMode="decimal" className={box} value={c.low} onChange={(e) => editCompound(i, { low: e.target.value })} />
            <input aria-label={`Compound ${i + 1} high`} placeholder="High" inputMode="decimal" className={box} value={c.high} onChange={(e) => editCompound(i, { high: e.target.value })} />
            <input aria-label={`Compound ${i + 1} source`} placeholder="Source" className={`${box} md:col-span-2`} value={c.source} onChange={(e) => editCompound(i, { source: e.target.value })} />
            <select aria-label={`Compound ${i + 1} source kind`} className={box} value={c.kind} onChange={(e) => editCompound(i, { kind: e.target.value })}>{KINDS.map((k) => <option key={k}>{k}</option>)}</select>
          </div>
        ))}
        <div className="flex gap-2">
          {form.compounds.length < 4 && <button type="button" onClick={() => edit({ compounds: [...form.compounds, { name: "", deg: "", low: "", high: "", source: "", kind: "USER_SUPPLIED" }] })} className="rounded border border-hairline px-3 py-1.5 text-sm text-gray-200">Add compound</button>}
          {form.compounds.length > 1 && <button type="button" onClick={() => edit({ compounds: form.compounds.slice(0, -1) })} className="rounded border border-hairline px-3 py-1.5 text-sm text-gray-200">Remove last</button>}
        </div>
      </section>
    </div>
  );

  const panels = result && o && lapPlot && cumPlot ? [
    { item: PANELS[0], body: (
      <ChartCard title="Lap time by lap" dataLabel={`${result.fuel_label}; compounds: ${result.curves.map((c) => c.label).join(" | ")}`} sample={resultSample}
        caption="Bands show your low and high wear. The red dashed line is the best one-stop lap. Fuel burns off, so lap time falls while wear pushes it up.">
        <Plot data={lapPlot.data as never} layout={lapPlot.layout} style={{ width: "100%", height: 340 }} useResizeHandler />
        <div className="flex items-center gap-3 text-xs text-zinc-300">
          <label htmlFor="lapscrub" className={lbl}>Inspect lap</label>
          <input id="lapscrub" type="range" min={1} max={nLaps} value={lap} onChange={(e) => setLap(Number(e.target.value))} className="flex-1 accent-[#C8F04B]" />
          <span className="font-mono">{lap}</span>
        </div>
        <div className="flex flex-wrap gap-x-5 font-mono text-xs text-zinc-300">
          {result.curves.map((c, i) => <span key={c.compound}>{c.compound}: {at?.[i]?.lap_s.toFixed(3)} s</span>)}
          <span>fuel {at?.[0]?.fuel_kg.toFixed(1)} kg</span>
        </div>
      </ChartCard>) },
    ...(result.curves.length > 1 ? [{ item: PANELS[1], body: (
      <ChartCard title="Gap between compounds over the race" dataLabel="running sum of the lap times above" sample={resultSample}
        caption="Below zero means that compound is ahead of the first one at that lap. Where the lines cross is where the wear catches up.">
        <Plot data={cumPlot.data as never} layout={cumPlot.layout} style={{ width: "100%", height: 280 }} useResizeHandler />
      </ChartCard>) }] : []),
  ] : [];

  return (
    <StudioShell
      pageId="stint"
      title="Stint and fuel"
      subtitle="Lap time lap by lap from the fuel burn and tire wear you supply. Every rate is yours and carries its source."
      status={result ? { label: resultSample ? "Illustrative sample" : "Plan built", tone: resultSample ? "idle" : "ok" } : { label: "Not run", tone: "idle" }}
      numbers={numbers}
      primaryAction={{ label: "Build stint plan", onClick: run, loading: busy }}
      secondaryActions={
        <>
          <button type="button" onClick={() => { setForm(SAMPLE_FORM); setIsSample(true); }} className="rounded border border-hairline px-2.5 py-1 text-xs text-gray-200 hover:text-signal">Load illustrative sample</button>
          <span className="text-xs text-zinc-500">The sample is made-up round numbers to show the screen. It is marked as such on every chart.</span>
        </>
      }
      leftCards={result && o ? (
        <VerdictRail
          status="NOT_RUN"
          statusLabel={resultSample ? "Illustrative sample" : "Plan built"}
          heroes={[
            { label: o.stops_worth_it ? "Stopping gains" : "A stop costs", value: Math.abs(o.gain_vs_best_no_stop_s).toFixed(2), unit: "s" },
            { label: "Best one stop", value: `${o.first_compound} to ${o.second_compound}, after lap ${o.stop_after_lap}` },
            { label: "Best without a stop", value: result.best_no_stop.compound },
          ]}
        >
          <p className="text-xs text-gray-400">{o.stops_worth_it ? "Stopping pays on the rates you entered." : "A stop does not pay on the rates you entered."}</p>
        </VerdictRail>
      ) : undefined}
      numbersColumn={result && rows.length > 0 ? { rows } : undefined}
      footer={{ runAt, acceptance: null }}
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      inventory={INVENTORY}
    >
      <div className="flex flex-col gap-3 p-0">
        <StudioCard title="Race inputs" testId="stint-inputs">{inputs}</StudioCard>
        {err && <div role="alert" className="rounded border border-fault/50 bg-panel px-3 py-2 text-sm text-fault">{err}</div>}
        {panels.length > 0 ? <div aria-live="polite" className="space-y-3"><PanelDeck layers={layers} deck={deck} panels={panels} />{result ? <p className="text-xs text-zinc-500">{result.note}</p> : null}</div> : null}
      </div>
    </StudioShell>
  );
}
