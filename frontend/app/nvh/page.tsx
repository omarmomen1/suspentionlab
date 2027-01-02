"use client";
import { useMemo, useState, Suspense } from "react";
import Plot from "../../components/sim/Plot";
import StudioShell from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import VerdictRail from "../../components/v2/VerdictRail";
import PanelChips from "../../components/studio/PanelChips";
import ParamInput, { ParamGroup } from "../../components/studio/analysis/ParamInput";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { NVH_INVENTORY, NVH_PANELS } from "../../components/studio/inventories-setup-analysis";
import { CockpitNumber, panelClassName, panelVisibility } from "../../components/studio/viewMode";
import { useUndoRedo } from "../../hooks/useUndoRedo";
import { GRID, INK, LIME, MUTED, limeLayout } from "../../lib/chartTheme";
import { nvhTransmissibility } from "../../lib/nvhTransmissibility";
import { springRateLabel } from "../../lib/springRateAxis";

/** The page passes the rate through unchanged: lib/nvhTransmissibility.ts documents its k_s as
 *  "suspension spring rate at the wheel" and models no motion ratio, and the note beside the
 *  input says the same. So neither "at the spring seat" nor "at the wheel" describes the number
 *  the user typed; the label states the gap rather than picking one. */
export const NVH_SPRING_RATE_LABEL = springRateLabel("unresolved");

const DEFAULT_PARAMS = {
  m_s: 300.0,
  m_u: 35.0,
  k_s: 25000.0,
  c: 1500.0,
  k_t: 200000.0,
  bushing_stiffness: 1000000.0,
};

const fmt = (v: number, d: number) => new Intl.NumberFormat("en-US", { maximumFractionDigits: d, minimumFractionDigits: d }).format(v);
const fmtInt = (v: number) => new Intl.NumberFormat("en-US", { maximumFractionDigits: 3 }).format(v);

const BANDS = [
  { x0: 30, x1: 50, label: "Boom 30-50 Hz" },
  { x0: 100, x1: 200, label: "Roar 100-200 Hz" },
];

function NVHDashboard() {
  const [params, setParams, { undo, redo, reset, canUndo, canRedo }] = useUndoRedo(DEFAULT_PARAMS);
  const layers = useStudioLayers("nvh");
  const [activePanel, setActivePanel] = useState(NVH_PANELS[0].id);

  const results = useMemo(() => nvhTransmissibility(params), [params]);


  // The only values on this page are the ones the transfer model computes.
  const { peakTx, peakFreq } = results;

  const numbers: CockpitNumber[] = [
    { id: "nvh.number.boom", label: "Boom-region response", value: fmt(results.maxBoom, 1), unit: "dB", tone: "ok", hint: "30-50 Hz, A-weighted, relative to input, not SPL" },
    { id: "nvh.number.roar", label: "Roar-region response", value: fmt(results.maxRoar, 1), unit: "dB", tone: "ok", hint: "100-200 Hz, A-weighted, relative to input, not SPL" },
    { id: "nvh.number.peak_transmissibility", label: "Peak transmissibility", value: fmt(peakTx, 4), unit: "m/m", tone: "ok" },
    { id: "nvh.number.peak_frequency", label: "Frequency of peak", value: fmt(peakFreq, 1), unit: "Hz", tone: "ok" },
  ];

  const visibility = panelVisibility(layers.mode, NVH_PANELS, layers.pinned, activePanel);
  const showPanel = (id: string) => {
    setActivePanel(id);
    if (layers.mode === "full" && typeof document !== "undefined") {
      document.getElementById(`panel-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  const freqs = Array.from(results.freqs);
  const bandShapes = BANDS.map((b) => ({
    type: "rect", xref: "x", yref: "paper", x0: b.x0, x1: b.x1, y0: 0, y1: 1,
    fillcolor: "rgba(200,240,75,0.06)", line: { width: 0 }, layer: "below",
  }));
  const bandNotes = BANDS.map((b) => ({
    x: (b.x0 + b.x1) / 2, y: 0.03, xref: "x", yref: "paper", text: b.label, showarrow: false,
    yanchor: "bottom", font: { color: MUTED, size: 10 },
  }));

  const plotCfg = { responsive: true, displayModeBar: false };

  const rows = [
    { label: "Sprung mass", value: fmtInt(params.m_s), unit: "kg" },
    { label: "Unsprung mass", value: fmtInt(params.m_u), unit: "kg" },
    { label: NVH_SPRING_RATE_LABEL, value: fmtInt(params.k_s), unit: "N/m" },
    { label: "Damping", value: fmtInt(params.c), unit: "Ns/m" },
    { label: "Tire stiffness", value: fmtInt(params.k_t), unit: "N/m" },
    { label: "Bushing stiffness (in series with the spring)", value: fmtInt(params.bushing_stiffness), unit: "N/m" },
  ];

  return (
    <StudioShell
      pageId="nvh"
      title="Acoustic NVH"
      subtitle="High-frequency analyzer, 0-250 Hz"
      methodLabel="2-DOF transmissibility, A-weighted"
      status={{ label: "Client-side preview", tone: "idle" }}
      numbers={numbers}
      aboveNumbers={
        <p data-testid="nvh-defaults-note" className="rounded border border-white/10 bg-white/5 px-2.5 py-2 text-xs leading-snug text-zinc-400">
          These results use the generic defaults in this panel - 300 kg sprung, 35 kg unsprung, 25 N/mm
          spring, 1.5 kN s/m damper, 200 N/mm tyre - not your garage vehicle. This page does not read it.
        </p>
      }
      onUndo={canUndo ? undo : undefined}
      onRedo={canRedo ? redo : undefined}
      onReset={reset}
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      leftCards={
        <>
<VerdictRail status="NOT_RUN" statusLabel="Client-side preview" heroes={[]} solverVersion="client-side 2-DOF preview">
            <p data-testid="nvh-scope-note" className="text-xs leading-relaxed text-gray-400">
              Relative trend from a 2-DOF transmissibility model with A-weighting. Not an absolute
              sound-pressure prediction; no cavity or panel model. Use for setup-to-setup comparison only.
            </p>
            <p data-testid="nvh-path-note" className="text-xs leading-relaxed text-gray-400">
              The path it models: road, then the tyre as a spring to ground, then the unsprung mass,
              then the spring in series with the top mount, then the body, with the damper between
              wheel and body.
            </p>
          </VerdictRail>
          <StudioCard title="Test conditions" testId="nvh-test-conditions">
            <dl className="space-y-1 text-xs">
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Range</dt><dd className="font-mono text-gray-100">0.1 to 250 Hz</dd></div>
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Points</dt><dd className="font-mono text-gray-100">{results.freqs.length}</dd></div>
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Boom band</dt><dd className="font-mono text-gray-100">30 to 50 Hz</dd></div>
              <div className="flex items-baseline justify-between gap-2"><dt className="text-gray-400">Roar band</dt><dd className="font-mono text-gray-100">100 to 200 Hz</dd></div>
            </dl>
          </StudioCard>
        </>
      }
      numbersColumn={{
        rows,
        allInputs: (
          <div className="space-y-4" data-testid="nvh-all-inputs">
            <ParamGroup title="Mass and stiffness">
              <ParamInput id="nvh-m-s" label="Sprung mass" unit="kg" value={params.m_s} onChange={(v) => setParams({ ...params, m_s: v })} />
              <ParamInput id="nvh-m-u" label="Unsprung mass" unit="kg" value={params.m_u} onChange={(v) => setParams({ ...params, m_u: v })} />
              <ParamInput id="nvh-k-s" label={NVH_SPRING_RATE_LABEL} unit="N/m" step={500} value={params.k_s} onChange={(v) => setParams({ ...params, k_s: v })} />
              <ParamInput id="nvh-c" label="Damping" unit="Ns/m" step={50} value={params.c} onChange={(v) => setParams({ ...params, c: v })} />
              <ParamInput id="nvh-k-t" label="Tire stiffness" unit="N/m" step={10000} value={params.k_t} onChange={(v) => setParams({ ...params, k_t: v })} />
            </ParamGroup>
            <p className="text-xs leading-snug text-gray-500">
              This preview uses the spring rate directly as the wheel rate and does not model motion ratio.
            </p>
            <ParamGroup title="Elastokinematics">
              <ParamInput id="nvh-bush" label="Bushing stiffness" unit="N/m" step={100000} value={params.bushing_stiffness} onChange={(v) => setParams({ ...params, bushing_stiffness: v })} />
              <p className="text-xs leading-snug text-zinc-500">
                Stiffness of the bushing between wheel and body, in series with the suspension spring:
                the model uses k_spring x k_bushing / (k_spring + k_bushing). No solver receives it.
              </p>
            </ParamGroup>
          </div>
        ),
      }}
      footer={{ build: "client-side 2-DOF preview", acceptance: null }}
      inventory={NVH_INVENTORY}
    >
      <StudioCard title="Transfer gain" bodyClassName="p-0">
        <div className="space-y-3 p-2">
          <div>
            <span className="inline-block rounded border border-white/10 bg-white/5 px-2 py-0.5 text-xs text-gray-400">Client-Side Interactive Solver (Preview)</span>
          </div>
          <section
            id="panel-nvh.panel.transmissibility"
            data-testid="nvh-panel-transmissibility"
            className={panelClassName(visibility, "nvh.panel.transmissibility")}
          >
            <Plot
              data={[{ x: freqs, y: Array.from(results.txMag), type: "scatter", mode: "lines", name: "Structural transmissibility", line: { color: LIME, width: 2 } }]}
              layout={limeLayout("Structural transmissibility, 0 to 250 Hz", "Frequency (Hz)", "Transmissibility (m/m)", {
                yaxis: { title: { text: "Transmissibility (m/m)" }, type: "log", gridcolor: GRID },
                shapes: bandShapes,
                annotations: bandNotes,
                showlegend: false,
              })}
              useResizeHandler style={{ width: "100%", height: 380 }} config={plotCfg}
            />
          </section>
          <section
            id="panel-nvh.panel.a_weighted"
            data-testid="nvh-panel-a-weighted"
            className={panelClassName(visibility, "nvh.panel.a_weighted")}
          >
            <Plot
              data={[{ x: freqs, y: Array.from(results.aWeightedDb), type: "scatter", mode: "lines", name: "A-weighted transfer gain", line: { color: INK, width: 2 } }]}
              layout={limeLayout("A-Weighted Transfer Gain (dB), 0 to 250 Hz", "Frequency (Hz)", "dB (A-wtd, rel.)", {
                shapes: bandShapes,
                annotations: bandNotes,
                showlegend: false,
              })}
              useResizeHandler style={{ width: "100%", height: 380 }} config={plotCfg}
            />
          </section>
        </div>
        <PanelChips
          panels={NVH_PANELS}
          activeId={activePanel}
          pinned={layers.pinned}
          onShow={showPanel}
          onPin={layers.pin}
          variant="in-card"
        />
      </StudioCard>
    </StudioShell>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<div className="flex h-full items-center justify-center text-sm text-gray-400">Loading environment&hellip;</div>}>
      <NVHDashboard />
    </Suspense>
  );
}
