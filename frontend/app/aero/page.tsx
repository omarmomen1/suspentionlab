"use client";

import { useMemo, useState } from "react";
import { apiJson } from "../../lib/api";
import Plot from "../../components/sim/Plot";
import ChartCard from "../../components/charts/ChartCard";
import { FAULT, LIME, limeLayout } from "../../lib/chartTheme";
import { AERO_KINDS, EMPTY_AERO, parseAero, SAMPLE_AERO, type AeroForm, type AeroResult } from "../../lib/aeroModel";

const box = "w-full rounded-lg bg-black/40 border border-white/10 p-2 text-sm font-mono text-gray-200";
const lbl = "text-xs font-bold uppercase tracking-wider text-zinc-400";

type Grid = { front: number[]; rear: number[]; cl: number[][]; cd: number[][] };

export default function AeroPage() {
  const [form, setForm] = useState<AeroForm>(EMPTY_AERO);
  const [isSample, setIsSample] = useState(false);
  const [grid, setGrid] = useState<Grid | null>(null);
  const [res, setRes] = useState<AeroResult | null>(null);
  const [resSample, setResSample] = useState(false);
  const [view, setView] = useState<"surface" | "heatmap">("surface");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const edit = (patch: Partial<AeroForm>) => { setForm((f) => ({ ...f, ...patch })); setIsSample(false); };

  async function run() {
    setErr(null); setBusy(true);
    try {
      const { form: g, request } = parseAero(form);
      const out = await apiJson<AeroResult>("/api/v1/apexsim/aero-map/evaluate", { method: "POST", body: JSON.stringify(request) });
      setGrid(g); setRes(out); setResSample(isSample);
    } catch (e) {
      setRes(null); setGrid(null);
      setErr(e instanceof Error ? e.message : "The map could not be evaluated.");
    } finally { setBusy(false); }
  }

  const ok = useMemo(() => (res?.points ?? []).filter((p) => p.status === "OK"), [res]);
  const out = useMemo(() => (res?.points ?? []).filter((p) => p.status !== "OK"), [res]);

  const plot = useMemo(() => {
    if (!grid || !res) return null;
    const pts = {
      x: ok.map((p) => p.rear_rh_mm), y: ok.map((p) => p.front_rh_mm), name: "Operating points", mode: "markers+text",
      text: ok.map((_, i) => String(i + 1)), textposition: "top center", marker: { color: FAULT, size: 6 },
      hovertemplate: "front %{y} mm, rear %{x} mm<extra>point</extra>",
    };
    if (view === "heatmap") {
      return {
        data: [{ z: grid.cl, x: grid.rear, y: grid.front, type: "heatmap", colorscale: [[0, "#10140a"], [1, LIME]], colorbar: { title: { text: "CL" } }, hovertemplate: "front %{y} mm, rear %{x} mm: %{z:.3f}<extra></extra>" }, pts],
        layout: limeLayout("CL over ride height", "Rear ride height (mm)", "Front ride height (mm)"),
      };
    }
    const z3 = ok.map((p) => p.cl as number);
    return {
      data: [
        { z: grid.cl, x: grid.rear, y: grid.front, type: "surface", colorscale: [[0, "#10140a"], [1, LIME]], showscale: false, opacity: 0.92, hovertemplate: "front %{y} mm, rear %{x} mm: CL %{z:.3f}<extra></extra>" },
        { x: ok.map((p) => p.rear_rh_mm), y: ok.map((p) => p.front_rh_mm), z: z3, type: "scatter3d", mode: "markers+text", text: ok.map((_, i) => String(i + 1)), marker: { color: FAULT, size: 4 }, name: "Operating points" },
      ],
      layout: limeLayout("CL over ride height", "", "", { scene: { xaxis: { title: { text: "Rear RH (mm)" } }, yaxis: { title: { text: "Front RH (mm)" } }, zaxis: { title: { text: "CL" } }, camera: { eye: { x: 1.6, y: -1.6, z: 0.9 } } }, margin: { l: 0, r: 0, t: 40, b: 0 } }),
    };
  }, [grid, res, ok, view]);

  return (
    <main id="main-content" className="p-4 md:p-8 overflow-y-auto h-full space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold text-white">Aero map</h1>
        <p className="text-sm text-zinc-400 max-w-3xl">Your front and rear ride-height map as a surface, with the operating points you pick and the slope at each, which is how many CL points one millimetre of ride height costs. The map is your CFD or tunnel data. It is interpolated, never extended past its edges, and no lap time is derived from it here.</p>
      </header>

      <section className="grid md:grid-cols-3 gap-3">
        <label className="space-y-1 block md:col-span-2"><span className={lbl}>Map source</span>
          <input aria-label="Map source" className={box} value={form.source} onChange={(e) => edit({ source: e.target.value })} /></label>
        <label className="space-y-1 block"><span className={lbl}>Source kind</span>
          <select aria-label="Map source kind" className={box} value={form.kind} onChange={(e) => edit({ kind: e.target.value })}>{AERO_KINDS.map((k) => <option key={k}>{k}</option>)}</select></label>
        <label className="space-y-1 block"><span className={lbl}>Front ride heights (mm)</span>
          <input aria-label="Front ride heights" className={box} value={form.front} onChange={(e) => edit({ front: e.target.value })} /></label>
        <label className="space-y-1 block"><span className={lbl}>Rear ride heights (mm)</span>
          <input aria-label="Rear ride heights" className={box} value={form.rear} onChange={(e) => edit({ rear: e.target.value })} /></label>
        <label className="space-y-1 block"><span className={lbl}>Operating points (front, rear, speed m/s)</span>
          <textarea aria-label="Operating points" rows={3} className={box} value={form.points} onChange={(e) => edit({ points: e.target.value })} /></label>
        <label className="space-y-1 block"><span className={lbl}>CL grid (one row per front ride height)</span>
          <textarea aria-label="CL grid" rows={6} className={box} value={form.cl} onChange={(e) => edit({ cl: e.target.value })} /></label>
        <label className="space-y-1 block"><span className={lbl}>CD grid (same shape)</span>
          <textarea aria-label="CD grid" rows={6} className={box} value={form.cd} onChange={(e) => edit({ cd: e.target.value })} /></label>
      </section>

      <div className="flex flex-wrap gap-2 items-center">
        <button onClick={run} disabled={busy} className="px-4 py-2 rounded-lg bg-signal text-carbon font-bold text-sm disabled:opacity-50">{busy ? "Working" : "Plot map"}</button>
        <button type="button" onClick={() => { setForm(SAMPLE_AERO); setIsSample(true); }} className="px-4 py-2 rounded-lg border border-white/15 text-sm text-gray-200">Load illustrative sample</button>
        <span className="text-xs text-zinc-500">The sample is a made-up smooth surface to show the screen, labelled as such on every chart.</span>
      </div>
      {err && <div role="alert" className="text-sm text-rose-400">{err}</div>}

      {res && grid && plot && (
        <section className="space-y-5" aria-live="polite">
          <ChartCard title="CL over ride height" dataLabel={res.label} sample={resSample}
            caption="Surface is your supplied grid. Red numbered markers are your operating points, placed by the service. Sign and units of CL are whatever your source uses.">
            <div className="flex gap-2" role="group" aria-label="Chart view">
              {(["surface", "heatmap"] as const).map((v) => (
                <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)}
                  className={"px-3 py-1 rounded-lg text-xs border " + (view === v ? "border-signal text-signal" : "border-white/15 text-gray-300")}>{v === "surface" ? "3D surface" : "Flat heatmap"}</button>
              ))}
            </div>
            <Plot data={plot.data as never} layout={plot.layout} style={{ width: "100%", height: 420 }} useResizeHandler />
          </ChartCard>

          <div className="overflow-x-auto">
            <table className="text-sm font-mono w-full max-w-4xl">
              <thead><tr className="text-zinc-400 text-left"><th className="pr-4">#</th><th className="pr-4">Front (mm)</th><th className="pr-4">Rear (mm)</th><th className="pr-4">CL</th><th className="pr-4">CD</th><th className="pr-4">CL/CD</th><th className="pr-4">dCL per mm front</th><th>dCL per mm rear</th></tr></thead>
              <tbody>
                {ok.map((p, i) => (
                  <tr key={i} className="text-gray-200"><td className="pr-4">{i + 1}</td><td className="pr-4">{p.front_rh_mm}</td><td className="pr-4">{p.rear_rh_mm}</td><td className="pr-4">{p.cl?.toFixed(3)}</td><td className="pr-4">{p.cd?.toFixed(3)}</td><td className="pr-4">{p.cl_over_cd?.toFixed(2) ?? "n/a"}</td><td className="pr-4">{p.dcl_per_mm_front?.toFixed(4)}</td><td>{p.dcl_per_mm_rear?.toFixed(4)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
          {out.length > 0 && (
            <div role="status" className="text-sm text-zinc-300">
              Outside the map and not extrapolated: {out.map((p) => `front ${p.front_rh_mm}, rear ${p.rear_rh_mm}`).join("; ")}.
            </div>
          )}
          <p className="text-xs text-zinc-500">{res.lap_time_effect}. {res.model}</p>
        </section>
      )}
    </main>
  );
}
