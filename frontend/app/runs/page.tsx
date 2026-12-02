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
import { LIME, MUTED, OK, FAULT, limeLayout } from "../../lib/chartTheme";
import {
  EMPTY_BUDGET, EMPTY_SEAL, explainRunError, parseBudget, parseSeal, SAMPLE_BUDGET, SAMPLE_SEAL,
  type BudgetForm, type BudgetResult, type SealForm, type SealResult,
} from "../../lib/runsModel";

const PANELS = [
  item("runs.panel.budget", "Lap-time budget", "panel", 2),
  item("runs.panel.seal", "Seal a run", "panel", 2),
  item("runs.panel.verify", "Verify a sealed run", "panel", 2),
];
const INVENTORY = [
  item("runs.number.delta", "Lap time delta", "number", 1),
  item("runs.number.off_by", "Budget off by", "number", 1),
  item("runs.number.label", "Run label", "number", 1),
  item("runs.number.export", "Export as a result", "number", 1),
  item("runs.number.tolerance", "Budget tolerance", "number", 3),
  item("runs.number.hash", "SHA-256 (short)", "number", 3),
  item("runs.number.intact", "Seal check", "number", 3),
  ...PANELS,
  item("runs.action.budget", "Check budget", "action", 1),
  item("runs.action.seal", "Seal run", "action", 1),
  item("runs.action.verify", "Verify", "action", 1),
  item("runs.action.sample_budget", "Load budget sample", "action", 2),
  item("runs.action.sample_seal", "Load run sample", "action", 2),
  item("runs.detail.hash", "SHA-256 of the canonical record", "detail", 3),
];
const box = "w-full rounded-lg bg-black/40 border border-white/10 p-2 text-sm font-mono text-gray-200";
const lbl = "text-xs font-bold uppercase tracking-wider text-zinc-400";
const btn = "px-4 py-2 rounded-lg bg-signal text-carbon font-bold text-sm disabled:opacity-50";
const ghost = "px-4 py-2 rounded-lg border border-white/15 text-sm text-gray-200";

export default function RunsPage() {
  const [bf, setBf] = useState<BudgetForm>(EMPTY_BUDGET);
  const [bSample, setBSample] = useState(false);
  const [budget, setBudget] = useState<BudgetResult | null>(null);
  const [budgetSample, setBudgetSample] = useState(false);
  const [bErr, setBErr] = useState<string | null>(null);

  const [sf, setSf] = useState<SealForm>(EMPTY_SEAL);
  const [sSample, setSSample] = useState(false);
  const [seal, setSeal] = useState<SealResult | null>(null);
  const [sealSample, setSealSample] = useState(false);
  const [sErr, setSErr] = useState<string | null>(null);

  const [recText, setRecText] = useState("");
  const [hash, setHash] = useState("");
  const [intact, setIntact] = useState<boolean | null>(null);
  const [vErr, setVErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [runAt, setRunAt] = useState<string | null>(null);
  const stamp = () => setRunAt(new Date().toISOString().slice(0, 16).replace("T", " "));

  async function runBudget() {
    setBErr(null); setBusy(true);
    try {
      const out = await apiJson<BudgetResult>("/api/v1/runs/budget", { method: "POST", body: JSON.stringify(parseBudget(bf)) });
      setBudget(out); setBudgetSample(bSample); stamp();
    } catch (e) { setBudget(null); setBErr(e instanceof Error ? explainRunError(e.message) : "Could not check the budget."); }
    finally { setBusy(false); }
  }

  async function runSeal() {
    setSErr(null); setBusy(true); setIntact(null); setVErr(null);
    try {
      const out = await apiJson<SealResult>("/api/v1/runs/seal", { method: "POST", body: JSON.stringify(parseSeal(sf)) });
      setSeal(out); setSealSample(sSample); stamp();
      setRecText(JSON.stringify(out.record, null, 1)); setHash(out.sha256);
    } catch (e) { setSeal(null); setSErr(e instanceof Error ? explainRunError(e.message) : "Could not seal the run."); }
    finally { setBusy(false); }
  }

  async function runVerify() {
    setVErr(null); setIntact(null); setBusy(true);
    try {
      let record: unknown;
      try { record = JSON.parse(recText); } catch { throw new Error("The record is not valid JSON."); }
      const out = await apiJson<{ intact: boolean }>("/api/v1/runs/verify", { method: "POST", body: JSON.stringify({ record, sha256: hash.trim() }) });
      setIntact(out.intact);
    } catch (e) { setVErr(e instanceof Error ? explainRunError(e.message) : "Could not verify."); }
    finally { setBusy(false); }
  }

  const waterfall = useMemo(() => {
    if (!budget) return null;
    return {
      data: [{
        type: "waterfall", orientation: "v", x: [...budget.terms.map((t) => t.subsystem), "Lap delta"],
        measure: [...budget.terms.map(() => "relative"), "total"], y: [...budget.terms.map((t) => t.delta_s), 0],
        text: [...budget.terms.map((t) => `${t.delta_s > 0 ? "+" : ""}${t.delta_s.toFixed(3)}`), `${budget.delta_s > 0 ? "+" : ""}${budget.delta_s.toFixed(3)}`],
        textposition: "outside", connector: { line: { color: "#5B6472" } },
        increasing: { marker: { color: "#8B93A1" } }, decreasing: { marker: { color: LIME } }, totals: { marker: { color: "#E5E7EB" } },
        hovertemplate: "%{x}: %{text} s<extra></extra>",
      }],
      layout: limeLayout("Where the lap time went", "", "Lap time change (s), negative is faster", { showlegend: false, margin: { l: 70, r: 20, t: 40, b: 70 } }),
    };
  }, [budget]);

  const layers = useStudioLayers("runs");
  const deck = usePanelDeck(layers, PANELS);
  const dash = (x: number) => (x < 1e-9 ? "0" : x.toFixed(4));
  const numbers: CockpitNumber[] = [
    ...(budget ? [
      { id: "runs.number.delta", label: "Lap time delta", value: `${budget.delta_s > 0 ? "+" : ""}${budget.delta_s.toFixed(3)}`, unit: "s", tone: (budget.delta_s <= 0 ? "ok" : "plain") as "ok" | "plain" },
      { id: "runs.number.off_by", label: "Budget off by", value: dash(budget.conservation_check_s), unit: "s", tone: (budget.conservation_check_s <= budget.tolerance_s ? "ok" : "plain") as "ok" | "plain" },
    ] : []),
    ...(seal ? [
      { id: "runs.number.label", label: "Run label", value: String(seal.record.label), tone: "plain" as const },
      { id: "runs.number.export", label: "Export as a result", value: seal.export_allowed_as_result ? "allowed" : "not allowed", tone: (seal.export_allowed_as_result ? "ok" : "plain") as "ok" | "plain" },
    ] : []),
    ...(intact !== null ? [{ id: "runs.number.intact", label: "Seal check", value: intact ? "intact" : "broken", tone: (intact ? "ok" : "plain") as "ok" | "plain" }] : []),
  ];
  if (numbers.length % 2 === 1) {
    if (budget) numbers.push({ id: "runs.number.tolerance", label: "Budget tolerance", value: String(budget.tolerance_s), unit: "s", tone: "plain" });
    else if (seal) numbers.push({ id: "runs.number.hash", label: "SHA-256", value: seal.sha256.slice(0, 8), tone: "plain" });
  }
  const filled = (v: string) => v.trim() !== "" && v.trim() !== "{}";
  const rows = [
    ...(filled(bf.runId) ? [{ label: "Budget run", value: bf.runId }] : []),
    ...(filled(bf.refId) ? [{ label: "Reference run", value: bf.refId }] : []),
    ...(filled(bf.delta) ? [{ label: "Lap time delta", value: bf.delta, unit: "s" }] : []),
    ...(budget ? [{ label: "Budget terms", value: String(budget.terms.length) }] : []),
    ...(filled(sf.runId) ? [{ label: "Sealed run", value: sf.runId }] : []),
    ...(filled(sf.tire) ? [{ label: "Tyre data", value: sf.tire }] : []),
    ...(filled(sf.logged) ? [{ label: "Logged lap", value: sf.logged }] : []),
    ...(filled(sf.tol) ? [{ label: "Tolerance", value: sf.tol, unit: "s" }] : []),
    ...(filled(sf.achieved) ? [{ label: "Achieved difference", value: sf.achieved, unit: "s" }] : []),
  ];
  const panels = [
    { item: PANELS[0], body: (
      <div className="space-y-3">
        <div className="grid md:grid-cols-3 gap-3">
          <label className="space-y-1 block"><span className={lbl}>Run id</span><input aria-label="Budget run id" className={box} value={bf.runId} onChange={(e) => { setBf({ ...bf, runId: e.target.value }); setBSample(false); }} /></label>
          <label className="space-y-1 block"><span className={lbl}>Reference run id</span><input aria-label="Reference run id" className={box} value={bf.refId} onChange={(e) => { setBf({ ...bf, refId: e.target.value }); setBSample(false); }} /></label>
          <label className="space-y-1 block"><span className={lbl}>Lap time delta (s)</span><input aria-label="Lap time delta" className={box} value={bf.delta} onChange={(e) => { setBf({ ...bf, delta: e.target.value }); setBSample(false); }} /></label>
          <label className="space-y-1 block md:col-span-3"><span className={lbl}>Terms (subsystem | lap time change s | change | sensitivity id)</span>
            <textarea aria-label="Budget terms" rows={4} className={box} value={bf.terms} onChange={(e) => { setBf({ ...bf, terms: e.target.value }); setBSample(false); }} /></label>
        </div>
        <div className="flex flex-wrap gap-2 items-center">
          <button onClick={runBudget} disabled={busy} className={btn}>Check budget</button>
          <button type="button" onClick={() => { setBf(SAMPLE_BUDGET); setBSample(true); }} className={ghost}>Load budget sample</button>
        </div>
        {bErr && <div role="alert" className="text-sm text-rose-400">{bErr}</div>}
        {budget && waterfall && (
          <ChartCard title="Lap-time budget" dataLabel={`${budget.run_id} against ${budget.reference_run_id}`} sample={budgetSample}
            caption={`Terms add up to the delta within ${budget.tolerance_s} s (off by ${budget.conservation_check_s < 1e-9 ? "0" : budget.conservation_check_s.toFixed(4)} s). Biggest term first.`}>
            <Plot data={waterfall.data as never} layout={waterfall.layout} style={{ width: "100%", height: 340 }} useResizeHandler />
          </ChartCard>
        )}
      </div>
    ) },
    { item: PANELS[1], body: (
      <div className="space-y-3">
        <div className="grid md:grid-cols-3 gap-3">
          <label className="space-y-1 block"><span className={lbl}>Run id</span><input aria-label="Seal run id" className={box} value={sf.runId} onChange={(e) => { setSf({ ...sf, runId: e.target.value }); setSSample(false); }} /></label>
          <label className="space-y-1 block"><span className={lbl}>Created at</span><input aria-label="Created at" className={box} value={sf.createdAt} onChange={(e) => { setSf({ ...sf, createdAt: e.target.value }); setSSample(false); }} /></label>
          <label className="space-y-1 block"><span className={lbl}>Tyre data source</span><input aria-label="Tyre data source" className={box} value={sf.tire} onChange={(e) => { setSf({ ...sf, tire: e.target.value }); setSSample(false); }} /></label>
          {(["track", "car", "setup", "models", "result"] as const).map((k) => (
            <label key={k} className="space-y-1 block"><span className={lbl}>{k} (JSON object)</span>
              <textarea aria-label={`Seal ${k}`} rows={2} className={box} value={sf[k]} onChange={(e) => { setSf({ ...sf, [k]: e.target.value }); setSSample(false); }} /></label>
          ))}
          <label className="space-y-1 block"><span className={lbl}>Provenance (one line each)</span>
            <textarea aria-label="Provenance" rows={2} className={box} value={sf.provenance} onChange={(e) => { setSf({ ...sf, provenance: e.target.value }); setSSample(false); }} /></label>
          <label className="space-y-1 block"><span className={lbl}>Logged lap id (optional)</span><input aria-label="Logged lap id" className={box} value={sf.logged} onChange={(e) => { setSf({ ...sf, logged: e.target.value }); setSSample(false); }} /></label>
          <label className="space-y-1 block"><span className={lbl}>Tolerance (s)</span><input aria-label="Tolerance" className={box} value={sf.tol} onChange={(e) => { setSf({ ...sf, tol: e.target.value }); setSSample(false); }} /></label>
          <label className="space-y-1 block"><span className={lbl}>Achieved difference (s)</span><input aria-label="Achieved difference" className={box} value={sf.achieved} onChange={(e) => { setSf({ ...sf, achieved: e.target.value }); setSSample(false); }} /></label>
        </div>
        <div className="flex flex-wrap gap-2 items-center">
          <button onClick={runSeal} disabled={busy} className={btn}>Seal run</button>
          <button type="button" onClick={() => { setSf(SAMPLE_SEAL); setSSample(true); }} className={ghost}>Load run sample</button>
          <span className="text-xs text-zinc-500">Sealing here only computes the hash. Nothing is stored.</span>
        </div>
        {sErr && <div role="alert" className="text-sm text-rose-400">{sErr}</div>}

        {seal && (
          <div className="rounded-xl border border-white/10 p-4 space-y-2" aria-live="polite">
            <div className="flex flex-wrap items-center gap-2">
              <span className={"text-xs font-bold tracking-wider px-2 py-0.5 rounded border " + (sealSample ? "border-white/30 text-gray-300" : "border-signal/50 text-signal")}>{sealSample ? "SAMPLE DATA, NOT A CAR" : "YOUR DATA"}</span>
              <span className="text-sm font-bold text-white">Label: {String(seal.record.label)}</span>
              <span className="text-sm" style={{ color: seal.export_allowed_as_result ? OK : MUTED }}>{seal.export_allowed_as_result ? "Can be exported as a result" : "Cannot be exported as a result"}</span>
            </div>
            {seal.note && <p className="text-xs text-zinc-400">{seal.note}</p>}
            <p className="text-xs text-zinc-500">SHA-256 of the canonical record:</p>
            <code className="block break-all text-xs text-gray-200">{seal.sha256}</code>
          </div>
        )}

      </div>
    ) },
    { item: PANELS[2], body: (
        <div className="space-y-2">
            <p className="text-xs text-zinc-400">Seal a run above and its record is filled in here, or paste a record and its hash. Edit one character and verify again to see the seal break.</p>
            <label className="space-y-1 block"><span className={lbl}>Record (JSON)</span>
              <textarea aria-label="Record to verify" rows={8} className={box} value={recText} onChange={(e) => { setRecText(e.target.value); setIntact(null); }} /></label>
            <label className="space-y-1 block"><span className={lbl}>SHA-256</span>
              <input aria-label="Hash to verify" className={box} value={hash} onChange={(e) => { setHash(e.target.value); setIntact(null); }} /></label>
            <button onClick={runVerify} disabled={busy} className={btn}>Verify</button>
            {vErr && <div role="alert" className="text-sm text-rose-400">{vErr}</div>}
            {intact !== null && (
              <div role="status" className="text-sm font-bold" style={{ color: intact ? OK : FAULT }}>
                {intact ? "Intact: the record matches its hash." : "NOT intact: the record or the hash has changed."}
              </div>
            )}
          </div>
    ) },
  ];
  return (
    <StudioShell
      pageId="runs"
      title="Run registry"
      subtitle="A lap-time budget must add up. A sealed run carries a hash. A run stays PREDICTION until it is correlated against a logged lap."
      status={seal ? { label: String(seal.record.label), tone: "idle" } : { label: "Nothing sealed", tone: "idle" }}
      numbers={numbers}
      leftCards={
        <>
        <VerdictRail
          status={intact === false ? "FAILED" : "NOT_RUN"}
          statusLabel={intact === null ? (seal ? String(seal.record.label) : "Nothing sealed") : intact ? "Seal intact" : "Seal broken"}
          heroes={[
            ...(budget ? [{ label: "Budget", value: budget.ok ? "adds up" : "does not add up" }] : []),
            ...(seal ? [{ label: "Export as a result", value: seal.export_allowed_as_result ? "allowed" : "not allowed" }] : []),
          ]}
        />
        <StudioCard title="What this page does" testId="runs-scope">
          <p className="text-xs text-gray-300">Sealing here only computes the hash. Nothing is stored.</p>
          <p className="mt-2 text-xs text-gray-500">Correlating a run against a logged lap is a separate step. This page seals and checks; it does not grade a run.</p>
          {(budgetSample || sealSample) && <p className="mt-2 text-xs text-signal">Showing illustrative sample data, not a car.</p>}
        </StudioCard>
        </>
      }
      numbersColumn={rows.length ? { rows } : undefined}
      footer={{ runAt, inputHash: seal?.sha256 ? seal.sha256.slice(0, 12) + "..." : null, acceptance: null }}
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      inventory={INVENTORY}
    >
      <div className="flex flex-col gap-3">
        <PanelDeck layers={layers} deck={deck} panels={panels} caption="Click any panel to bring it into the cockpit. The budget, the seal and the verify check each live in their own panel." />
      </div>
    </StudioShell>
  );
}
