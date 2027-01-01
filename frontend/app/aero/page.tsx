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
import { AERO_INVENTORY, AERO_PANELS } from "../../components/studio/inventories-setup-analysis";
import { panelClassName, panelVisibility } from "../../components/studio/viewMode";
import { AERO_KINDS, EMPTY_AERO, parseAero, SAMPLE_AERO, type AeroForm, type AeroResult } from "../../lib/aeroModel";

const box = fieldClass;
const nf = (v: number, d: number) => new Intl.NumberFormat("en-US", { maximumFractionDigits: d, minimumFractionDigits: d }).format(v);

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
  const [ranAt, setRanAt] = useState<string | null>(null);
  const layers = useStudioLayers("aero");
  const [activePanel, setActivePanel] = useState(AERO_PANELS[0].id);

  const edit = (patch: Partial<AeroForm>) => { setForm((f) => ({ ...f, ...patch })); setIsSample(false); };

  async function run() {
    setErr(null); setBusy(true);
    try {
      const { form: g, request } = parseAero(form);
      const out = await apiJson<AeroResult>("/api/v1/apexsim/aero-map/evaluate", { method: "POST", body: JSON.stringify(request) });
      setGrid(g); setRes(out); setResSample(isSample);
      setRanAt(new Date().toISOString().slice(0, 19).replace("T", " ") + " UTC");
    } catch (e) {
      setRes(null); setGrid(null); setRanAt(null);
      setErr(e instanceof Error ? e.message : "The map could not be evaluated.");
    } finally { setBusy(false); }
  }

  const ok = useMemo(() => (res?.points ?? []).filter((p) => p.status === "OK"), [res]);
  const out = useMemo(() => (res?.points ?? []).filter((p) => p.status !== "OK"), [res]);

  const plot = useMemo(() => {
    if (!grid || !res) return null;
    const pts = {
      x: ok.map((p) => p.rear_rh_mm), y: ok.map((p) => p.front_rh_mm), name: "Operating points", mode: "markers+text",
      text: ok.map((_, i) => String(i + 1)), textposition: "top center", marker: { color: INK, size: 6 },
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
        { x: ok.map((p) => p.rear_rh_mm), y: ok.map((p) => p.front_rh_mm), z: z3, type: "scatter3d", mode: "markers+text", text: ok.map((_, i) => String(i + 1)), marker: { color: INK, size: 4 }, name: "Operating points" },
      ],
      layout: limeLayout("CL over ride height", "", "", { scene: { xaxis: { title: { text: "Rear RH (mm)" } }, yaxis: { title: { text: "Front RH (mm)" } }, zaxis: { title: { text: "CL" } }, camera: { eye: { x: 1.6, y: -1.6, z: 0.9 } } }, margin: { l: 0, r: 0, t: 40, b: 0 } }),
    };
  }, [grid, res, ok, view]);

  const solved = Boolean(res && grid && plot);
  const clVals = ok.map((p) => p.cl as number);
  const ldVals = ok.map((p) => p.cl_over_cd).filter((v): v is number => typeof v === "number");
  const slopes = ok.flatMap((p) => [p.dcl_per_mm_front, p.dcl_per_mm_rear]).filter((v): v is number => typeof v === "number");
  const numbers: CockpitNumber[] = solved && ok.length > 0 ? [
    { id: "aero.number.points", label: "Operating points on the map", value: `${ok.length} of ${res?.points.length ?? 0}` },
    { id: "aero.number.cl_range", label: "CL at the points", value: ok.length === 1 ? nf(clVals[0], 3) : `${nf(Math.min(...clVals), 3)} to ${nf(Math.max(...clVals), 3)}` },
    ...(ldVals.length ? [{ id: "aero.number.best_ld", label: "Best CL/CD", value: nf(Math.max(...ldVals), 2) }] : []),
    ...(slopes.length ? [{ id: "aero.number.max_slope", label: "Steepest dCL per mm", value: nf(Math.max(...slopes.map(Math.abs)), 4), unit: "CL/mm" }] : []),
  ] : [];

  const visibility = panelVisibility(layers.mode, AERO_PANELS, layers.pinned, activePanel);
  const showPanel = (id: string) => {
    setActivePanel(id);
    if (layers.mode === "full" && typeof document !== "undefined") document.getElementById(`panel-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  const range = (v: number[]) => `${nf(Math.min(...v), 0)} to ${nf(Math.max(...v), 0)}`;
  const rows = res && grid ? [
    { label: "Map source", value: res.label },
    { label: "Map size", value: `${grid.front.length} x ${grid.rear.length}` },
    { label: "Front ride height", value: range(grid.front), unit: "mm" },
    { label: "Rear ride height", value: range(grid.rear), unit: "mm" },
    { label: "Extrapolation", value: res.extrapolation },
    { label: "Operating points", value: String(res.points.length) },
  ] : [];

  const verdictBody = err ? (
    <p role="alert" className="break-words text-xs text-fault">{err}</p>
  ) : solved && res ? (
    <p className="text-xs leading-relaxed text-gray-300">{res.lap_time_effect ? `${res.lap_time_effect}.` : ""} {res.model}</p>
  ) : (
    <p className="text-xs leading-relaxed text-gray-400">Not run. Enter your front and rear ride-height map and the operating points, then plot. The map is interpolated linearly between the grid nodes you gave, never extended past its edges, and no lap time is derived from it here.</p>
  );

  return (
    <StudioShell
      pageId="aero"
      title="Aero map"
      subtitle="CL over front and rear ride height"
      methodLabel="Your CFD or tunnel map"
      status={{ label: busy ? "Working" : solved ? "Computed" : err ? "Failed" : "Not run", tone: busy ? "idle" : solved ? "ok" : err ? "bad" : "idle" }}
      numbers={numbers}
      primaryAction={{ label: "Plot map", onClick: run, loading: busy }}
      secondaryActions={<SecondaryButton onClick={() => { setForm(SAMPLE_AERO); setIsSample(true); }}>Load illustrative sample</SecondaryButton>}
      onReset={() => { setForm(EMPTY_AERO); setIsSample(false); setRes(null); setGrid(null); setErr(null); setRanAt(null); }}
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      leftCards={
        <>
          <VerdictRail
            status={busy ? "RUNNING" : err ? "FAILED" : solved ? "OK" : "NOT_RUN"}
            statusLabel={busy ? "Working" : err ? "Failed" : solved ? "Computed" : "Not run"}
            heroes={[]}
            solverVersion="aero-map evaluate service"
          >
            <div data-testid="aero-verdict" className="break-words">{verdictBody}</div>
          </VerdictRail>
          <StudioCard title="Test conditions" testId="aero-test-conditions">
            <dl className="space-y-1 text-xs">
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Source kind</dt><dd className="font-mono text-gray-100">{form.kind}</dd></div>
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Data</dt><dd className="font-mono text-gray-100">{solved ? (resSample ? "sample, not a car" : "your data") : "none yet"}</dd></div>
            </dl>
          </StudioCard>
        </>
      }
      numbersColumn={res && grid ? { rows } : undefined}
      footer={{ build: "aero-map evaluate service", runAt: ranAt, acceptance: null }}
      inventory={AERO_INVENTORY}
    >
      <div className="flex flex-col gap-3">
        <StudioCard title="Map and operating points" testId="aero-inputs">
          <div className="grid gap-3 md:grid-cols-3">
            <FormField label="Map source" className="md:col-span-2">
              <input aria-label="Map source" className={box} value={form.source} onChange={(e) => edit({ source: e.target.value })} />
            </FormField>
            <FormField label="Source kind">
              <select aria-label="Map source kind" className={box} value={form.kind} onChange={(e) => edit({ kind: e.target.value })}>{AERO_KINDS.map((k) => <option key={k}>{k}</option>)}</select>
            </FormField>
            <FormField label="Front ride heights (mm)">
              <input aria-label="Front ride heights" className={box} value={form.front} onChange={(e) => edit({ front: e.target.value })} />
            </FormField>
            <FormField label="Rear ride heights (mm)">
              <input aria-label="Rear ride heights" className={box} value={form.rear} onChange={(e) => edit({ rear: e.target.value })} />
            </FormField>
            <FormField label="Operating points (front, rear, speed m/s)">
              <textarea aria-label="Operating points" rows={3} className={box} value={form.points} onChange={(e) => edit({ points: e.target.value })} />
            </FormField>
            <FormField label="Reference area (m², class-typical)">
              <input aria-label="Reference area" className={box} value={form.area} onChange={(e) => edit({ area: e.target.value })} />
            </FormField>
            <FormField label="CL grid (one row per front ride height)">
              <textarea aria-label="CL grid" rows={6} className={box} value={form.cl} onChange={(e) => edit({ cl: e.target.value })} />
            </FormField>
            <FormField label="CD grid (same shape)">
              <textarea aria-label="CD grid" rows={6} className={box} value={form.cd} onChange={(e) => edit({ cd: e.target.value })} />
            </FormField>
          </div>
          <p className="mt-2 text-xs text-gray-500">The sample is a made-up smooth surface to show the screen, labelled as such on every chart. The reference area is a class-typical 1.70 m², not a measured area for your car: with an area and a speed, each operating point also reports downforce and drag.</p>
        </StudioCard>

        {solved && res && grid && plot ? (
          <StudioCard title="Results" bodyClassName="p-0" testId="aero-results">
            <div className="space-y-3 p-2" aria-live="polite">
              <section id="panel-aero.panel.surface" data-testid="aero-panel-surface" className={panelClassName(visibility, "aero.panel.surface")}>
                <ChartCard title="CL over ride height" dataLabel={res.label} sample={resSample}
                  caption="Surface is your supplied grid. White numbered markers are your operating points, placed by the service. Sign and units of CL are whatever your source uses.">
                  <div className="flex gap-2" role="group" aria-label="Chart view">
                    {(["surface", "heatmap"] as const).map((v) => (
                      <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)}
                        className={"rounded border px-3 py-1 text-xs " + (view === v ? "border-signal text-signal" : "border-hairline text-gray-300")}>{v === "surface" ? "3D surface" : "Flat heatmap"}</button>
                    ))}
                  </div>
                  <Plot data={plot.data as never} layout={plot.layout} style={{ width: "100%", height: 380 }} useResizeHandler config={{ displayModeBar: false, responsive: true }} />
                </ChartCard>
              </section>
              <section id="panel-aero.panel.table" data-testid="aero-panel-table" className={panelClassName(visibility, "aero.panel.table")}>
                <DataTable
                  head={["#", "Front (mm)", "Rear (mm)", "CL", "CD", "CL/CD", "dCL per mm front", "dCL per mm rear", "Downforce (N)", "Drag (N)"]}
                  rows={ok.map((p, i) => [i + 1, p.front_rh_mm, p.rear_rh_mm, p.cl?.toFixed(3), p.cd?.toFixed(3), p.cl_over_cd?.toFixed(2) ?? "n/a", p.dcl_per_mm_front?.toFixed(4), p.dcl_per_mm_rear?.toFixed(4), p.downforce_n?.toFixed(0) ?? "n/a", p.drag_n?.toFixed(0) ?? "n/a"])}
                />
              </section>
              {out.length > 0 && (
                <div role="status" className="px-1 text-xs text-gray-300">
                  Outside the map and not extrapolated: {out.map((p) => `front ${p.front_rh_mm}, rear ${p.rear_rh_mm}`).join("; ")}.
                </div>
              )}
            </div>
            <PanelChips panels={AERO_PANELS} activeId={activePanel} pinned={layers.pinned} onShow={showPanel} onPin={layers.pin} variant="in-card" />
          </StudioCard>
        ) : null}
      </div>
    </StudioShell>
  );
}
