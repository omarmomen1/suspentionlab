"use client";

import { useMemo, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { apiJson } from "../../lib/api";
import Plot from "../../components/sim/Plot";
import ChartCard from "../../components/charts/ChartCard";
import { LIME, MUTED, FAULT, limeLayout } from "../../lib/chartTheme";
import {
  EMPTY_BUDGET, EMPTY_SEAL, explainRunError, parseBudget, parseSeal, SAMPLE_BUDGET, SAMPLE_SEAL,
  type BudgetForm, type BudgetResult, type SealForm, type SealResult,
} from "../../lib/runsModel";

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

  async function runBudget() {
    setBErr(null); setBusy(true);
    try {
      const out = await apiJson<BudgetResult>("/api/v1/runs/budget", { method: "POST", body: JSON.stringify(parseBudget(bf)) });
      setBudget(out); setBudgetSample(bSample);
    } catch (e) { setBudget(null); setBErr(e instanceof Error ? explainRunError(e.message) : "Could not check the budget."); }
    finally { setBusy(false); }
  }

  async function runSeal() {
    setSErr(null); setBusy(true); setIntact(null); setVErr(null);
    try {
      const out = await apiJson<SealResult>("/api/v1/runs/seal", { method: "POST", body: JSON.stringify(parseSeal(sf)) });
      setSeal(out); setSealSample(sSample);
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
        increasing: { marker: { color: MUTED } }, decreasing: { marker: { color: LIME } }, totals: { marker: { color: "#E5E7EB" } },
        hovertemplate: "%{x}: %{text} s<extra></extra>",
      }],
      layout: limeLayout("Where the lap time went", "", "Lap time change (s), negative is faster", { showlegend: false, margin: { l: 70, r: 20, t: 40, b: 70 } }),
    };
  }, [budget]);

  return (
    <main id="main-content" className="p-4 md:p-8 overflow-y-auto h-full space-y-10">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold text-white">Run registry</h1>
        <p className="text-sm text-zinc-400 max-w-3xl">Three checks on a run. A lap-time budget must add up to the lap delta and every term must cite its sensitivity. A sealed run carries a hash, so an edit is caught. A run stays labelled PREDICTION until it is correlated against a logged lap.</p>
      </header>

      <section className="space-y-3" aria-labelledby="budget-h">
        <h2 id="budget-h" className="text-lg font-bold text-white">Lap-time budget</h2>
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
        {bErr && <div role="alert" className="text-sm text-red-400">{bErr}</div>}
        {budget && waterfall && (
          <ChartCard title="Lap-time budget" dataLabel={`${budget.run_id} against ${budget.reference_run_id}`} sample={budgetSample}
            caption={`Terms add up to the delta within ${budget.tolerance_s} s (off by ${budget.conservation_check_s < 1e-9 ? "0" : budget.conservation_check_s.toFixed(4)} s). Biggest term first.`}>
            <Plot data={waterfall.data as never} layout={waterfall.layout} style={{ width: "100%", height: 340 }} useResizeHandler />
          </ChartCard>
        )}
      </section>

      <section className="space-y-3" aria-labelledby="seal-h">
        <h2 id="seal-h" className="text-lg font-bold text-white">Seal and verify a run</h2>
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
        {sErr && <div role="alert" className="text-sm text-red-400">{sErr}</div>}

        {seal && (
          <div className="rounded-xl border border-white/10 p-4 space-y-2" aria-live="polite">
            <div className="flex flex-wrap items-center gap-2">
              <span className={"text-xs font-bold tracking-wider px-2 py-0.5 rounded border " + (sealSample ? "border-white/25 text-zinc-300" : "border-signal/50 text-signal")}>{sealSample ? <><AlertTriangle size={12} aria-hidden="true" className="inline mr-1 -mt-0.5" />SAMPLE DATA, NOT A CAR</> : "YOUR DATA"}</span>
              <span className="text-sm font-bold text-white">Label: {String(seal.record.label)}</span>
              <span className="text-sm" style={{ color: seal.export_allowed_as_result ? LIME : MUTED }}>{seal.export_allowed_as_result ? "Can be exported as a result" : "Cannot be exported as a result"}</span>
            </div>
            {seal.note && <p className="text-xs text-zinc-400">{seal.note}</p>}
            <p className="text-xs text-zinc-500">SHA-256 of the canonical record:</p>
            <code className="block break-all text-xs text-gray-200">{seal.sha256}</code>
          </div>
        )}

        {seal && (
          <div className="space-y-2">
            <h3 className="text-sm font-bold text-white">Verify</h3>
            <p className="text-xs text-zinc-400">The sealed record is filled in below. Edit one character and verify again to see the seal break.</p>
            <label className="space-y-1 block"><span className={lbl}>Record (JSON)</span>
              <textarea aria-label="Record to verify" rows={8} className={box} value={recText} onChange={(e) => { setRecText(e.target.value); setIntact(null); }} /></label>
            <label className="space-y-1 block"><span className={lbl}>SHA-256</span>
              <input aria-label="Hash to verify" className={box} value={hash} onChange={(e) => { setHash(e.target.value); setIntact(null); }} /></label>
            <button onClick={runVerify} disabled={busy} className={btn}>Verify</button>
            {vErr && <div role="alert" className="text-sm text-red-400">{vErr}</div>}
            {intact !== null && (
              <div role="status" className="text-sm font-bold" style={{ color: intact ? LIME : FAULT }}>
                {intact ? "Intact: the record matches its hash." : "NOT intact: the record or the hash has changed."}
              </div>
            )}
          </div>
        )}
      </section>
      <p className="text-xs" style={{ color: MUTED }}>Correlating a run against a logged lap is a separate step. This page seals and checks; it does not grade a run.</p>
    </main>
  );
}
