"use client";

import { useEffect, useState } from "react";
import { apiJson } from "../../lib/api";
import { clearDraft, EMPTY_DRAFT, isEmptyDraft, loadDraft, saveDraft } from "../../lib/preraceDraft";
import Plot from "../../components/sim/Plot";
import ChartCard from "../../components/charts/ChartCard";
import StudioShell, { CockpitNumber } from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import VerdictRail from "../../components/v2/VerdictRail";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import PanelDeck, { usePanelDeck } from "../../components/records/PanelDeck";
import { item } from "../../components/records/items";
import { LIME, limeLayout } from "../../lib/chartTheme";
import { isSampleDraft, rankedChanges, SAMPLE_DRAFT } from "../../lib/preraceCharts";

type Row = { parameter: string; unit: string; baseline: number | null; candidate: number | null; delta: number | null; changed: boolean; note?: string };
type Rec = { parameter: string; change: string; expected_delta_lap_s: number; label: string; confidence: { level: string; why: string } };
type Brief = {
  label: string;
  setup_sheet: { baseline_label: string; candidate_label: string; rows: Row[] };
  session_comparison: { verdict: string; mean_delta_s: number | null; standard_error_s?: number; reason: string | null; rule: string; baseline: { n: number; best_s: number | null; mean_s: number | null }; candidate: { n: number; best_s: number | null; mean_s: number | null } };
  recommendations: { change_first: Rec | null; do: Rec[]; avoid: Rec[]; confidence_rule: string; reason_empty: string | null };
};

const PANELS = [
  item("prerace.panel.spread", "Lap spread by session", "panel", 2),
  item("prerace.panel.effects", "Known effects, fastest first", "panel", 2),
  item("prerace.panel.setup", "Setup sheet", "panel", 2),
  item("prerace.panel.doavoid", "Do and avoid", "panel", 2),
];
const INVENTORY = [
  item("prerace.number.verdict", "Session verdict", "number", 1),
  item("prerace.number.mean_delta", "Mean difference", "number", 1),
  item("prerace.number.base_best", "Baseline best lap", "number", 1),
  item("prerace.number.cand_best", "Candidate best lap", "number", 1),
  item("prerace.control.sessions", "Baseline and candidate: label, source, lap times", "control", 2),
  item("prerace.control.setup", "Setup lines", "control", 2),
  item("prerace.control.effects", "Known effects lines", "control", 2),
  item("prerace.action.build", "Build brief", "action", 1),
  item("prerace.action.sample", "Load illustrative sample", "action", 2),
  item("prerace.action.clear", "Clear saved inputs", "action", 3),
  item("prerace.detail.change_first", "Change first", "detail", 1),
  ...PANELS,
  item("prerace.detail.rules", "Comparison rule and confidence rule", "detail", 3),
];
const num = (s: string) => s.split(/[\s,;]+/).filter(Boolean).map(Number);
const f3 = (v: number | null | undefined) => (v == null ? "n/a" : v.toFixed(3));

const SAMPLE_SETUP = "rear_ride_height, mm, 42, 38\narb_front, N/m, 45000, 45000";
const SAMPLE_SENS = "rear_ride_height, rear -2 mm, -0.12, 5, 0.03, PREDICTION";

export default function PreRacePage() {
  const [baseLabel, setBaseLabel] = useState("FP1");
  const [candLabel, setCandLabel] = useState("FP2");
  const [baseSource, setBaseSource] = useState("LOGGED");
  const [candSource, setCandSource] = useState("LOGGED");
  const [baseLaps, setBaseLaps] = useState("");
  const [candLaps, setCandLaps] = useState("");
  const [setupText, setSetupText] = useState("");
  const [sensText, setSensText] = useState("");
  const [brief, setBrief] = useState<Brief | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [restored, setRestored] = useState(false);
  const [hydrated, setHydrated] = useState(false);
  const [runAt, setRunAt] = useState<string | null>(null);
  const [snap, setSnap] = useState<{ base: number[]; cand: number[]; sample: boolean } | null>(null);

  useEffect(() => {
    const d = loadDraft(typeof window === "undefined" ? null : window.localStorage);
    if (d) {
      setBaseLabel(d.baseLabel); setCandLabel(d.candLabel);
      setBaseSource(d.baseSource); setCandSource(d.candSource);
      setBaseLaps(d.baseLaps); setCandLaps(d.candLaps);
      setSetupText(d.setupText); setSensText(d.sensText);
      if (!isEmptyDraft(d)) setRestored(true);
    }
    setHydrated(true);
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    const draft = { baseLabel, candLabel, baseSource, candSource, baseLaps, candLaps, setupText, sensText };
    if (isEmptyDraft(draft)) clearDraft(window.localStorage);
    else saveDraft(window.localStorage, draft);
  }, [hydrated, baseLabel, candLabel, baseSource, candSource, baseLaps, candLaps, setupText, sensText]);

  function clearSaved() {
    clearDraft(window.localStorage);
    setBaseLabel(EMPTY_DRAFT.baseLabel); setCandLabel(EMPTY_DRAFT.candLabel);
    setBaseSource(EMPTY_DRAFT.baseSource); setCandSource(EMPTY_DRAFT.candSource);
    setBaseLaps(""); setCandLaps(""); setSetupText(""); setSensText("");
    setBrief(null); setErr(null); setRestored(false);
  }

  async function run() {
    setErr(null);
    setBusy(true);
    try {
      const baseSetup: Record<string, { value: number; unit: string }> = {};
      const candSetup: Record<string, { value: number; unit: string }> = {};
      for (const line of setupText.split("\n").map((l) => l.trim()).filter(Boolean)) {
        const [name, unit, b, c] = line.split(",").map((x) => x.trim());
        if (!name || !Number.isFinite(Number(b)) || !Number.isFinite(Number(c))) throw new Error(`Setup line not understood: "${line}". Use: name, unit, baseline, candidate`);
        baseSetup[name] = { value: Number(b), unit: unit ?? "" };
        candSetup[name] = { value: Number(c), unit: unit ?? "" };
      }
      const sensitivities = sensText.split("\n").map((l) => l.trim()).filter(Boolean).map((line) => {
        const [parameter, change, delta, n, std, source] = line.split(",").map((x) => x.trim());
        if (!parameter || !Number.isFinite(Number(delta))) throw new Error(`Change line not understood: "${line}". Use: parameter, change, delta_lap_s, n_runs, std_s, LOGGED|PREDICTION`);
        return { parameter, change: change ?? "", delta_lap_s: Number(delta), n_runs: n ? Number(n) : 0, std_s: std ? Number(std) : null, source: (source || "PREDICTION").toUpperCase() };
      });
      const bl = num(baseLaps), cl = num(candLaps);
      if ([...bl, ...cl].some((x) => !Number.isFinite(x))) throw new Error("Lap times must be numbers in seconds.");
      const res = await apiJson<Brief>("/api/v1/prerace/brief", {
        method: "POST",
        body: JSON.stringify({
          baseline: { label: baseLabel, source: baseSource, setup: baseSetup, laps_s: bl },
          candidate: { label: candLabel, source: candSource, setup: candSetup, laps_s: cl },
          sensitivities,
        }),
      });
      setBrief(res);
      setRunAt(new Date().toISOString().slice(0, 16).replace("T", " "));
      setSnap({ base: bl, cand: cl, sample: isSampleDraft({ baseLaps, candLaps, setupText, sensText }) });
    } catch (e) {
      setBrief(null);
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  const box = "w-full rounded-lg bg-black/40 border border-white/10 p-2 text-sm font-mono text-gray-200";
  const c = brief?.session_comparison;
  function loadSample() {
    setBaseLabel(SAMPLE_DRAFT.baseLabel); setCandLabel(SAMPLE_DRAFT.candLabel);
    setBaseSource(SAMPLE_DRAFT.baseSource); setCandSource(SAMPLE_DRAFT.candSource);
    setBaseLaps(SAMPLE_DRAFT.baseLaps); setCandLaps(SAMPLE_DRAFT.candLaps);
    setSetupText(SAMPLE_DRAFT.setupText); setSensText(SAMPLE_DRAFT.sensText);
  }
  const ranked = brief ? rankedChanges(brief.recommendations) : [];
  const layers = useStudioLayers("prerace");
  const deck = usePanelDeck(layers, PANELS);
  const numbers: CockpitNumber[] = brief && c ? [
    { id: "prerace.number.verdict", label: "Session verdict", value: c.verdict.replace("_", " ").toLowerCase(), tone: "plain" },
    ...(c.mean_delta_s != null ? [{ id: "prerace.number.mean_delta", label: "Mean difference", value: c.mean_delta_s.toFixed(3), unit: "s" }] : []),
    ...(c.baseline.best_s != null ? [{ id: "prerace.number.base_best", label: `${brief.setup_sheet.baseline_label} best`, value: c.baseline.best_s.toFixed(3), unit: "s" }] : []),
    ...(c.candidate.best_s != null ? [{ id: "prerace.number.cand_best", label: `${brief.setup_sheet.candidate_label} best`, value: c.candidate.best_s.toFixed(3), unit: "s" }] : []),
  ] : [];
  if (brief && c && numbers.length % 2 === 1) numbers.push({ id: "prerace.number.laps", label: "Laps compared", value: `${c.baseline.n} / ${c.candidate.n}`, tone: "plain" });
  const rows = brief ? brief.setup_sheet.rows.filter((r) => r.candidate != null).map((r) => ({ label: r.parameter, value: String(r.candidate), unit: r.unit || undefined })) : [];
  const sheetPanel = brief ? { item: PANELS[2], body: (
    <div className="overflow-x-auto">
      <h2 className="mb-1 text-sm font-bold text-white">Setup sheet</h2>
      <table className="w-full max-w-3xl font-mono text-sm">
        <thead><tr className="text-left text-zinc-400"><th>Parameter</th><th>Unit</th><th>{brief.setup_sheet.baseline_label}</th><th>{brief.setup_sheet.candidate_label}</th><th>Delta</th></tr></thead>
        <tbody>
          {brief.setup_sheet.rows.map((r) => (
            <tr key={r.parameter} className={r.changed ? "text-white" : "text-zinc-500"}>
              <td className="pr-3">{r.parameter}</td><td className="pr-3">{r.unit}</td><td className="pr-3">{r.baseline ?? "n/a"}</td><td className="pr-3">{r.candidate ?? "n/a"}</td><td>{r.delta ?? "n/a"}{r.note ? ` (${r.note})` : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>) } : null;
  const panels = brief && c ? [
    snap && (snap.base.length > 0 || snap.cand.length > 0) ? { item: PANELS[0], body: (
      <ChartCard title="Lap spread by session" dataLabel={`${brief.setup_sheet.baseline_label} and ${brief.setup_sheet.candidate_label}`} sample={snap.sample}
        caption="Each dot is a lap you entered. The diamond is the mean the service computed. The spread is why a small mean difference may not be a real one.">
        <Plot
          data={[
            { type: "box", y: snap.base, name: brief.setup_sheet.baseline_label, boxpoints: "all", jitter: 0.4, pointpos: 0, marker: { color: "#8B93A1" }, line: { color: "#8B93A1" }, fillcolor: "rgba(139,147,161,0.12)" },
            { type: "box", y: snap.cand, name: brief.setup_sheet.candidate_label, boxpoints: "all", jitter: 0.4, pointpos: 0, marker: { color: LIME }, line: { color: LIME }, fillcolor: "rgba(200,240,75,0.12)" },
            { type: "scatter", mode: "markers", name: "Mean", x: [brief.setup_sheet.baseline_label, brief.setup_sheet.candidate_label], y: [c.baseline.mean_s, c.candidate.mean_s], marker: { symbol: "diamond", size: 11, color: "#E5E7EB" } },
          ] as never}
          layout={limeLayout("Lap times", "", "Lap time (s)", { showlegend: false })}
          style={{ width: "100%", height: 340 }} useResizeHandler />
      </ChartCard>) } : null,
    ranked.length > 0 ? { item: PANELS[1], body: (
      <ChartCard title="Known effects, fastest first" dataLabel="effects you entered" sample={snap?.sample ?? false}
        caption="Lap time change you entered for each known effect. Lime is faster, grey is slower. The service ranks them; confidence is in the lists below.">
        <Plot
          data={[{ type: "bar", orientation: "h", y: ranked.map((r) => r.label), x: ranked.map((r) => r.delta), marker: { color: ranked.map((r) => (r.delta < 0 ? LIME : "#5B6472")) }, text: ranked.map((r) => `${r.delta > 0 ? "+" : ""}${r.delta.toFixed(3)} s`), textposition: "auto", hovertemplate: "%{y}: %{x:.3f} s<extra></extra>" }] as never}
          layout={limeLayout("Effect on lap time", "Lap time change (s), negative is faster", "", { yaxis: { autorange: "reversed", gridcolor: "rgba(255,255,255,0.07)" }, margin: { l: 150, r: 20, t: 40, b: 50 } })}
          style={{ width: "100%", height: 60 + 56 * ranked.length }} useResizeHandler />
      </ChartCard>) } : null,
    sheetPanel,
    { item: PANELS[3], body: (
      <div className="space-y-3">
        {[["Do", brief.recommendations.do], ["Avoid", brief.recommendations.avoid]].map(([t, list]) => (
          <div key={t as string}>
            <h2 className="mb-1 text-sm font-bold text-white">{t as string}</h2>
            {(list as Rec[]).length === 0 ? <p className="text-sm text-zinc-500">None.</p> : (
              <ul className="space-y-1 text-sm text-zinc-200">
                {(list as Rec[]).map((r) => (<li key={r.parameter + r.change}>{r.change}: {r.expected_delta_lap_s.toFixed(3)} s, {r.confidence.level} ({r.confidence.why}), {r.label}</li>))}
              </ul>
            )}
          </div>
        ))}
      </div>) },
  ].filter((x): x is NonNullable<typeof x> => Boolean(x)) : [];

  return (
    <StudioShell
      pageId="prerace"
      title="Pre-race brief"
      subtitle="What changed, did it help, what to change first. Only the evidence you enter is used."
      status={brief ? { label: brief.label, tone: "idle" } : { label: "Not run", tone: "idle" }}
      numbers={numbers}
      primaryAction={{ label: "Build brief", onClick: run, loading: busy }}
      secondaryActions={
        <>
          <button type="button" onClick={loadSample} className="rounded border border-hairline px-2.5 py-1 text-xs text-gray-200 hover:text-signal">Load illustrative sample</button>
          {restored && (
            <span role="status" className="text-xs text-zinc-300">
              Restored your last inputs from this browser. <button type="button" onClick={clearSaved} className="text-signal underline">Clear saved inputs</button>
            </span>
          )}
          <span className="text-xs text-zinc-500">Inputs are kept in this browser only. Nothing is sent until you build a brief.</span>
        </>
      }
      leftCards={brief && c ? (
        <>
          <VerdictRail
            status="NOT_RUN"
            statusLabel={brief.label}
            heroes={[
              { label: "Change first", value: brief.recommendations.change_first ? brief.recommendations.change_first.change : null },
              ...(brief.recommendations.change_first ? [{ label: "Expected lap time change", value: brief.recommendations.change_first.expected_delta_lap_s.toFixed(3), unit: "s" }, { label: "Confidence", value: `${brief.recommendations.change_first.confidence.level}, ${brief.recommendations.change_first.label}` }] : []),
            ]}
          >
            {!brief.recommendations.change_first && <p className="text-xs text-zinc-300">No recommendation. {brief.recommendations.reason_empty ?? "No supplied effect has enough spread data to rank."}</p>}
          </VerdictRail>
          <StudioCard title="Session comparison" testId="prerace-comparison">
            <p className="text-xs text-zinc-300">
              {brief.setup_sheet.baseline_label}: {c.baseline.n} laps, mean {f3(c.baseline.mean_s)} s. {brief.setup_sheet.candidate_label}: {c.candidate.n} laps, mean {f3(c.candidate.mean_s)} s.
              {c.mean_delta_s != null && ` Standard error ${f3(c.standard_error_s)} s.`}
              {c.reason && ` ${c.reason}.`}
            </p>
            <p className="mt-2 text-xs text-zinc-500">{c.rule}</p>
          </StudioCard>
        </>
      ) : undefined}
      numbersColumn={rows.length ? { rows, title: "Setup (candidate)" } : undefined}
      footer={{ runAt, acceptance: null }}
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      inventory={INVENTORY}
    >
      <div className="flex flex-col gap-3">
        <StudioCard title="Inputs" testId="prerace-inputs">
          <div className="space-y-4">
      <section className="grid md:grid-cols-2 gap-4">
        {[["Baseline", baseLabel, setBaseLabel, baseSource, setBaseSource, baseLaps, setBaseLaps], ["Candidate", candLabel, setCandLabel, candSource, setCandSource, candLaps, setCandLaps]].map(([title, label, setLabel, src, setSrc, laps, setLaps]) => (
          <div key={title as string} className="space-y-2 p-3 rounded-xl border border-white/10 bg-white/[0.02]">
            <div className="text-xs font-bold uppercase tracking-wider text-zinc-400">{title as string}</div>
            <input aria-label={`${title} label`} className={box} value={label as string} onChange={(e) => (setLabel as (v: string) => void)(e.target.value)} />
            <select aria-label={`${title} source`} className={box} value={src as string} onChange={(e) => (setSrc as (v: string) => void)(e.target.value)}>
              <option value="LOGGED">LOGGED (real laps)</option>
              <option value="PREDICTION">PREDICTION (simulated)</option>
            </select>
            <textarea aria-label={`${title} lap times`} className={box} rows={2} placeholder="Lap times in seconds, comma or space separated: 130.9, 131.0, 130.8" value={laps as string} onChange={(e) => (setLaps as (v: string) => void)(e.target.value)} />
          </div>
        ))}
      </section>

      <section className="grid md:grid-cols-2 gap-4">
        <div>
          <label className="text-xs font-bold uppercase tracking-wider text-zinc-400">Setup (one per line: name, unit, baseline, candidate)</label>
          <textarea className={box} rows={5} placeholder={SAMPLE_SETUP} value={setupText} onChange={(e) => setSetupText(e.target.value)} />
        </div>
        <div>
          <label className="text-xs font-bold uppercase tracking-wider text-zinc-400">Known effects (parameter, change, delta_lap_s, n_runs, std_s, source)</label>
          <textarea className={box} rows={5} placeholder={SAMPLE_SENS} value={sensText} onChange={(e) => setSensText(e.target.value)} />
        </div>
      </section>

      <div className="flex flex-wrap gap-2 items-center">
        <button onClick={run} disabled={busy} className="px-4 py-2 rounded-lg bg-signal text-carbon font-bold text-sm disabled:opacity-50">{busy ? "Working" : "Build brief"}</button>
        <button type="button" onClick={loadSample} className="px-4 py-2 rounded-lg border border-white/15 text-sm text-gray-200">Load illustrative sample</button>
      </div>
          </div>
        </StudioCard>
        {err && <div role="alert" className="rounded border border-fault/50 bg-panel px-3 py-2 text-sm text-fault">{err}</div>}
        {brief ? <div aria-live="polite" className="space-y-3"><PanelDeck layers={layers} deck={deck} panels={panels} /><p className="text-xs text-zinc-500">{brief.recommendations.confidence_rule}</p></div> : null}
      </div>
    </StudioShell>
  );
}
