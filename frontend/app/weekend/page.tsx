"use client";

import { useMemo, useState } from "react";
import { apiJson } from "../../lib/api";
import Plot from "../../components/sim/Plot";
import ChartCard from "../../components/charts/ChartCard";
import { LIME, MUTED, WARN, limeLayout } from "../../lib/chartTheme";
import { EMPTY_WEEKEND, OBJECTIVE_NAMES, parseWeekend, SAMPLE_WEEKEND, type WeekendForm, type WeekendResult } from "../../lib/weekendModel";

const box = "w-full rounded-lg bg-black/40 border border-white/10 p-2 text-sm font-mono text-gray-200";
const lbl = "text-xs font-bold uppercase tracking-wider text-zinc-400";

export default function WeekendPage() {
  const [form, setForm] = useState<WeekendForm>(EMPTY_WEEKEND);
  const [isSample, setIsSample] = useState(false);
  const [res, setRes] = useState<WeekendResult | null>(null);
  const [resSample, setResSample] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const edit = (patch: Partial<WeekendForm>) => { setForm((f) => ({ ...f, ...patch })); setIsSample(false); };

  async function run() {
    setErr(null); setBusy(true);
    try {
      const body = parseWeekend(form);
      const out = await apiJson<WeekendResult>("/api/v1/prerace/weekend-plan", { method: "POST", body: JSON.stringify(body) });
      setRes(out); setResSample(isSample);
    } catch (e) {
      setRes(null);
      setErr(e instanceof Error ? e.message : "The plan could not be built.");
    } finally { setBusy(false); }
  }

  const objectives = useMemo(() => Object.entries(res?.plan ?? {}), [res]);
  const best = res?.two_changes_per_garage_minute ?? [];

  const tradePlot = (name: string, rows: { setup: string; trade_vs_pick_s: number; label: string; n_laps: number }[]) => ({
    data: [{
      type: "bar", orientation: "h", y: rows.map((r) => (r.trade_vs_pick_s === 0 ? `${r.setup} (pick)` : r.setup)), x: rows.map((r) => r.trade_vs_pick_s),
      marker: { color: rows.map((r) => (r.trade_vs_pick_s === 0 ? LIME : "#5B6472")) },
      text: rows.map((r) => `${r.trade_vs_pick_s === 0 ? "0.000 s" : "+" + r.trade_vs_pick_s.toFixed(3) + " s"} (${r.label === "LOGGED" ? r.n_laps + " logged laps" : "prediction"})`),
      textposition: "auto", hovertemplate: "%{y}: +%{x:.3f} s vs pick<extra></extra>",
    }],
    layout: limeLayout(`${OBJECTIVE_NAMES[name] ?? name}: lap time behind the pick`, "Seconds behind the pick", "", { yaxis: { autorange: "reversed", gridcolor: "rgba(255,255,255,0.07)" }, margin: { l: 120, r: 20, t: 40, b: 50 } }),
  });

  const gainPlot = best.length === 0 ? null : {
    data: [{
      type: "bar", orientation: "h", y: best.map((b) => b.change), x: best.map((b) => b.gain_s_per_garage_minute),
      marker: { color: LIME }, text: best.map((b) => `${(-b.delta_lap_s).toFixed(3)} s for ${b.minutes} min, ${b.confidence} confidence`), textposition: "auto",
      hovertemplate: "%{y}: %{x:.4f} s per garage minute<extra></extra>",
    }],
    layout: limeLayout("Best two changes per garage minute", "Lap time gained per garage minute (s)", "", { yaxis: { autorange: "reversed", gridcolor: "rgba(255,255,255,0.07)" }, margin: { l: 150, r: 20, t: 40, b: 50 } }),
  };

  return (
    <main id="main-content" className="p-4 md:p-8 overflow-y-auto h-full space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold text-white">Weekend plan</h1>
        <p className="text-sm text-zinc-400 max-w-3xl">Which setup is fastest for qualifying, the race and the wet, and which two changes give the most lap time per minute in the garage. It ranks only the lap times and changes you enter. An objective with no entries says so, and nothing is estimated.</p>
      </header>

      <section className="grid md:grid-cols-2 gap-3">
        <label className="space-y-1 block"><span className={lbl}>Outcomes (setup | objective | lap time s | laps | LOGGED or PREDICTION)</span>
          <textarea aria-label="Outcomes" rows={8} className={box} value={form.outcomes} onChange={(e) => edit({ outcomes: e.target.value })} /></label>
        <label className="space-y-1 block"><span className={lbl}>Changes (change | lap time change s | garage minutes | confidence)</span>
          <textarea aria-label="Changes" rows={8} className={box} value={form.changes} onChange={(e) => edit({ changes: e.target.value })} /></label>
      </section>

      <div className="flex flex-wrap gap-2 items-center">
        <button onClick={run} disabled={busy} className="px-4 py-2 rounded-lg bg-signal text-carbon font-bold text-sm disabled:opacity-50">{busy ? "Working" : "Build plan"}</button>
        <button type="button" onClick={() => { setForm(SAMPLE_WEEKEND); setIsSample(true); }} className="px-4 py-2 rounded-lg border border-white/15 text-sm text-gray-200">Load illustrative sample</button>
        <span className="text-xs text-zinc-500">The sample is made-up lap times to show the screen, labelled as such on every chart.</span>
      </div>
      {err && <div role="alert" className="text-sm text-rose-400">{err}</div>}

      {res && (
        <section className="space-y-5" aria-live="polite">
          <div className="grid lg:grid-cols-2 gap-5">
            {objectives.map(([name, p]) =>
              p.status === "OK" ? (
                <ChartCard key={name} title={`${OBJECTIVE_NAMES[name] ?? name}: pick ${p.pick}`} dataLabel={`${p.pick_label} lap time`} sample={resSample}
                  caption={p.pick_label === "PREDICTION" ? "The pick rests on a predicted lap, not a logged one." : "The pick rests on logged laps."}>
                  <Plot data={tradePlot(name, p.setups).data as never} layout={tradePlot(name, p.setups).layout} style={{ width: "100%", height: 60 + 52 * p.setups.length }} useResizeHandler />
                </ChartCard>
              ) : (
                <div key={name} role="status" className="rounded-xl border border-white/10 p-4 text-sm text-zinc-300">
                  <span className="font-bold text-white">{OBJECTIVE_NAMES[name] ?? name}</span>: no data entered, so no pick. Nothing is estimated.
                </div>
              ))}
          </div>

          {gainPlot ? (
            <ChartCard title="Changes worth the garage time" dataLabel="your entered estimates" sample={resSample}
              caption="Only changes that lower lap time are ranked. The gain is your own estimate, not a prediction made here.">
              <Plot data={gainPlot.data as never} layout={gainPlot.layout} style={{ width: "100%", height: 60 + 70 * best.length }} useResizeHandler />
            </ChartCard>
          ) : (
            <div role="status" className="text-sm text-zinc-300">No change that lowers lap time was entered, so nothing is ranked per garage minute.</div>
          )}

          {res.same_setup_quali_vs_race.length > 0 && (
            <div className="overflow-x-auto">
              <table className="text-sm font-mono w-full max-w-3xl">
                <caption className="text-left text-xs text-zinc-400 pb-1">Same setup, qualifying against race pace. Only setups with both entered.</caption>
                <thead><tr className="text-zinc-400 text-left"><th className="pr-4">Setup</th><th className="pr-4">Quali (s)</th><th className="pr-4">Race (s)</th><th>Gap (s)</th></tr></thead>
                <tbody>
                  {res.same_setup_quali_vs_race.map((r) => (
                    <tr key={r.setup} className="text-gray-200"><td className="pr-4">{r.setup}</td><td className="pr-4">{r.quali_lap_s.toFixed(3)}</td><td className="pr-4">{r.race_lap_s.toFixed(3)}</td><td>{(r.race_lap_s - r.quali_lap_s).toFixed(3)}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="text-xs" style={{ color: MUTED }}>{res.note}</p>
        </section>
      )}
    </main>
  );
}
