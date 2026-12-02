"use client";

import { useMemo, useState } from "react";
import { apiJson } from "../../lib/api";
import Plot from "../../components/sim/Plot";
import ChartCard from "../../components/charts/ChartCard";
import StudioShell, { CockpitNumber } from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import PanelDeck, { usePanelDeck } from "../../components/records/PanelDeck";
import { item } from "../../components/records/items";
import { LIME, MUTED, WARN, limeLayout } from "../../lib/chartTheme";
import { EMPTY_WEEKEND, OBJECTIVE_NAMES, parseWeekend, SAMPLE_WEEKEND, type WeekendForm, type WeekendResult } from "../../lib/weekendModel";

const PANELS = [
  item("weekend.panel.quali", "Qualifying pick", "panel", 2),
  item("weekend.panel.race", "Race pick", "panel", 2),
  item("weekend.panel.wet", "Wet pick", "panel", 2),
  item("weekend.panel.gain", "Changes worth the garage time", "panel", 2),
  item("weekend.panel.qvr", "Same setup, quali against race", "panel", 2),
];
const INVENTORY = [
  item("weekend.number.quali", "Qualifying pick", "number", 1),
  item("weekend.number.race", "Race pick", "number", 1),
  item("weekend.number.wet", "Wet pick", "number", 1),
  item("weekend.number.best_change", "Best change per garage minute", "number", 1),
  item("weekend.number.changes_ranked", "Changes ranked", "number", 3),
  item("weekend.control.outcomes", "Outcomes entry", "control", 2),
  item("weekend.control.changes", "Changes entry", "control", 2),
  item("weekend.action.build", "Build plan", "action", 1),
  item("weekend.action.sample", "Load illustrative sample", "action", 2),
  ...PANELS,
  item("weekend.detail.note", "Service note", "detail", 3),
];
const box = "w-full rounded-lg bg-black/40 border border-white/10 p-2 text-sm font-mono text-gray-200";
const lbl = "text-xs font-bold uppercase tracking-wider text-zinc-400";

export default function WeekendPage() {
  const [form, setForm] = useState<WeekendForm>(EMPTY_WEEKEND);
  const [isSample, setIsSample] = useState(false);
  const [res, setRes] = useState<WeekendResult | null>(null);
  const [resSample, setResSample] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [runAt, setRunAt] = useState<string | null>(null);

  const edit = (patch: Partial<WeekendForm>) => { setForm((f) => ({ ...f, ...patch })); setIsSample(false); };

  async function run() {
    setErr(null); setBusy(true);
    try {
      const body = parseWeekend(form);
      const out = await apiJson<WeekendResult>("/api/v1/prerace/weekend-plan", { method: "POST", body: JSON.stringify(body) });
      setRes(out); setResSample(isSample); setRunAt(new Date().toISOString().slice(0, 16).replace("T", " "));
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

  const layers = useStudioLayers("weekend");
  const deck = usePanelDeck(layers, PANELS);

  const pickNumber = (key: "quali" | "race" | "wet"): CockpitNumber | null => {
    const p = res?.plan[key];
    if (!p || p.status !== "OK" || !p.pick) return null;
    const top = p.setups.find((r) => r.trade_vs_pick_s === 0) ?? p.setups[0];
    return { id: `weekend.number.${key}`, label: `${OBJECTIVE_NAMES[key]} pick`, value: p.pick, unit: top ? `${top.lap_s.toFixed(3)} s` : undefined, tone: p.pick_label === "PREDICTION" ? "warn" : "ok", hint: p.pick_label };
  };
  const numbers: CockpitNumber[] = res ? [
    pickNumber("quali"), pickNumber("race"), pickNumber("wet"),
    best[0] ? { id: "weekend.number.best_change", label: "Best per garage minute", value: best[0].change, unit: `${best[0].gain_s_per_garage_minute.toFixed(4)} s/min`, tone: "ok" as const } : null,
  ].filter((n): n is CockpitNumber => Boolean(n)) : [];
  // The cockpit card is a 2x2 grid: keep it even with a real count, never a blank cell.
  if (res && numbers.length % 2 === 1) numbers.push({ id: "weekend.number.changes_ranked", label: "Changes ranked", value: String(best.length), tone: "plain" });

  const outcomeLines = form.outcomes.split("\n").filter((l) => l.trim()).length;
  const changeLines = form.changes.split("\n").filter((l) => l.trim()).length;
  const rows = [
    ...(outcomeLines ? [{ label: "Outcomes entered", value: String(outcomeLines) }] : []),
    ...(changeLines ? [{ label: "Changes entered", value: String(changeLines) }] : []),
    ...objectives.flatMap(([name, p]) => p.status === "OK" ? [{ label: `${OBJECTIVE_NAMES[name] ?? name} setups`, value: String(p.setups.length) }] : []),
    ...(res ? [{ label: "Quali vs race pairs", value: String(res.same_setup_quali_vs_race.length) }] : []),
  ];

  const objectivePanel = (key: string, idx: number) => {
    const p = res?.plan[key];
    if (!res || !p) return null;
    return { item: PANELS[idx], body: p.status === "OK" ? (
      <ChartCard title={`${OBJECTIVE_NAMES[key] ?? key}: pick ${p.pick}`} dataLabel={`${p.pick_label} lap time`} sample={resSample}
        caption={p.pick_label === "PREDICTION" ? "The pick rests on a predicted lap, not a logged one." : "The pick rests on logged laps."}>
        <Plot data={tradePlot(key, p.setups).data as never} layout={tradePlot(key, p.setups).layout} style={{ width: "100%", height: 60 + 52 * p.setups.length }} useResizeHandler />
      </ChartCard>
    ) : (
      <div role="status" className="rounded border border-hairline p-4 text-sm text-zinc-300">
        <span className="font-bold text-white">{OBJECTIVE_NAMES[key] ?? key}</span>: no data entered, so no pick. Nothing is estimated.
      </div>
    ) };
  };

  const panels = [
    objectivePanel("quali", 0), objectivePanel("race", 1), objectivePanel("wet", 2),
    res ? { item: PANELS[3], body: gainPlot ? (
      <ChartCard title="Changes worth the garage time" dataLabel="your entered estimates" sample={resSample}
        caption="Only changes that lower lap time are ranked. The gain is your own estimate, not a prediction made here.">
        <Plot data={gainPlot.data as never} layout={gainPlot.layout} style={{ width: "100%", height: 60 + 70 * best.length }} useResizeHandler />
      </ChartCard>
    ) : <div role="status" className="text-sm text-zinc-300">No change that lowers lap time was entered, so nothing is ranked per garage minute.</div> } : null,
    res && res.same_setup_quali_vs_race.length > 0 ? { item: PANELS[4], body: (
      <div className="overflow-x-auto">
        <table className="w-full max-w-3xl font-mono text-sm">
          <caption className="pb-1 text-left text-xs text-zinc-400">Same setup, qualifying against race pace. Only setups with both entered.</caption>
          <thead><tr className="text-left text-zinc-400"><th className="pr-4">Setup</th><th className="pr-4">Quali (s)</th><th className="pr-4">Race (s)</th><th>Gap (s)</th></tr></thead>
          <tbody>
            {res.same_setup_quali_vs_race.map((r) => (
              <tr key={r.setup} className="text-gray-200"><td className="pr-4">{r.setup}</td><td className="pr-4">{r.quali_lap_s.toFixed(3)}</td><td className="pr-4">{r.race_lap_s.toFixed(3)}</td><td>{(r.race_lap_s - r.quali_lap_s).toFixed(3)}</td></tr>
            ))}
          </tbody>
        </table>
      </div>) } : null,
  ].filter((x): x is NonNullable<typeof x> => Boolean(x));

  return (
    <StudioShell
      pageId="weekend"
      title="Weekend plan"
      subtitle="Which setup is fastest for qualifying, the race and the wet, and which two changes give the most lap time per garage minute."
      status={res ? { label: resSample ? "Illustrative sample" : "Plan built", tone: resSample ? "warn" : "ok" } : { label: "Not run", tone: "idle" }}
      numbers={numbers}
      primaryAction={{ label: "Build plan", onClick: run, loading: busy }}
      secondaryActions={
        <>
          <button type="button" onClick={() => { setForm(SAMPLE_WEEKEND); setIsSample(true); }} className="rounded border border-hairline px-2.5 py-1 text-xs text-gray-200 hover:text-signal">Load illustrative sample</button>
          <span className="text-xs text-zinc-500">The sample is made-up lap times to show the screen, labelled as such on every chart.</span>
        </>
      }
      leftCards={res ? (
        <StudioCard title="Basis" testId="weekend-basis">
          <ul className="space-y-1 text-xs text-gray-200">
            {objectives.map(([name, p]) => (
              <li key={name} className="flex justify-between gap-2"><span className="text-gray-400">{OBJECTIVE_NAMES[name] ?? name}</span><span className="font-mono">{p.status === "OK" ? p.pick_label : "no data entered"}</span></li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-gray-500">It ranks only the lap times and changes you enter. Nothing is estimated.</p>
        </StudioCard>
      ) : undefined}
      numbersColumn={rows.length ? { rows } : undefined}
      footer={{ runAt, acceptance: null }}
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      inventory={INVENTORY}
    >
      <div className="flex flex-col gap-3">
        <StudioCard title="Entries" testId="weekend-inputs">
          <div className="grid gap-3 md:grid-cols-2">
            <label className="block space-y-1"><span className={lbl}>Outcomes (setup | objective | lap time s | laps | LOGGED or PREDICTION)</span>
              <textarea aria-label="Outcomes" rows={8} className={box} value={form.outcomes} onChange={(e) => edit({ outcomes: e.target.value })} /></label>
            <label className="block space-y-1"><span className={lbl}>Changes (change | lap time change s | garage minutes | confidence)</span>
              <textarea aria-label="Changes" rows={8} className={box} value={form.changes} onChange={(e) => edit({ changes: e.target.value })} /></label>
          </div>
        </StudioCard>
        {err && <div role="alert" className="rounded border border-fault/50 bg-panel px-3 py-2 text-sm text-fault">{err}</div>}
        {res ? <div aria-live="polite" className="space-y-3"><PanelDeck layers={layers} deck={deck} panels={panels} /><p className="text-xs" style={{ color: MUTED }}>{res.note}</p></div> : null}
      </div>
    </StudioShell>
  );
}
