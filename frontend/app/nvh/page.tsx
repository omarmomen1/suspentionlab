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

  const results = useMemo(() => {
    const freqs = Array.from({ length: 500 }, (_, i) => 0.1 + (i * 249.9) / 499);
    const tx_mag = new Float32Array(500);
    const a_weighted_db = new Float32Array(500);

    for (let i = 0; i < freqs.length; i++) {
      const f = freqs[i];
      const w = 2 * Math.PI * f;

      // The bushing sits between the wheel and the body, in series with the
      // suspension spring, so the spring rate in the model is the series
      // combination of the two. It used to be added to the unsprung corner as
      // well, which is a parallel path no mounting produces: the same element
      // was in series in the numerator and in parallel in the denominator, so
      // the curve described no real arrangement. One path now.
      const kSpringSeries = (params.k_s * params.bushing_stiffness) / (params.k_s + params.bushing_stiffness);

      const z11_r = -params.m_s * w * w + kSpringSeries;
      const z11_i = w * params.c;

      const z12_r = -kSpringSeries;
      const z12_i = -w * params.c;

      const z22_r = -params.m_u * w * w + kSpringSeries + params.k_t;
      const z22_i = w * params.c;

      const det_r = z11_r * z22_r - z11_i * z22_i - (z12_r * z12_r - z12_i * z12_i);
      const det_i = z11_r * z22_i + z11_i * z22_r - (z12_r * z12_i + z12_i * z12_r);
      const abs_det = Math.sqrt(det_r * det_r + det_i * det_i);

      let tx = 0;
      if (abs_det > 1e-10) {
        const coef = params.k_t;
        const num_r = coef * z12_r;
        const num_i = coef * z12_i;
        const abs_num = Math.sqrt(num_r * num_r + num_i * num_i);
        tx = abs_num / abs_det;
      }

      tx_mag[i] = tx;

      const f2 = f * f;
      const r_a = (148693636 * f2 * f2) / ((f2 + 424.36) * Math.sqrt((f2 + 11599.29) * (f2 + 544496.41)) * (f2 + 148693636));
      const a_weight = r_a > 0 ? 20 * Math.log10(r_a) + 2.0 : -100;
      const db = 20 * Math.log10(Math.max(tx, 1e-6));
      a_weighted_db[i] = db + a_weight;
    }

    let max_boom = -Infinity;
    let max_roar = -Infinity;
    for (let i = 0; i < freqs.length; i++) {
      if (freqs[i] >= 30 && freqs[i] <= 50) max_boom = Math.max(max_boom, a_weighted_db[i]);
      if (freqs[i] >= 100 && freqs[i] <= 200) max_roar = Math.max(max_roar, a_weighted_db[i]);
    }

    return { freqs, tx_mag, a_weighted_db, max_boom, max_roar };
  }, [params]);


  // The only values on this page are the ones the transfer model computes below.
  let peakTx = -Infinity;
  let peakIdx = 0;
  for (let i = 0; i < results.tx_mag.length; i++) {
    if (results.tx_mag[i] > peakTx) {
      peakTx = results.tx_mag[i];
      peakIdx = i;
    }
  }
  const peakFreq = results.freqs[peakIdx];

  const numbers: CockpitNumber[] = [
    { id: "nvh.number.boom", label: "Boom-region response", value: fmt(results.max_boom, 1), unit: "dB", tone: "ok", hint: "30-50 Hz, A-weighted, relative to input, not SPL" },
    { id: "nvh.number.roar", label: "Roar-region response", value: fmt(results.max_roar, 1), unit: "dB", tone: "ok", hint: "100-200 Hz, A-weighted, relative to input, not SPL" },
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
    { label: "Spring rate", value: fmtInt(params.k_s), unit: "N/m" },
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
              <ParamInput id="nvh-k-s" label="Spring rate, at the spring" unit="N/m" step={500} value={params.k_s} onChange={(v) => setParams({ ...params, k_s: v })} />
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
              data={[{ x: freqs, y: Array.from(results.tx_mag), type: "scatter", mode: "lines", name: "Structural transmissibility", line: { color: LIME, width: 2 } }]}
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
              data={[{ x: freqs, y: Array.from(results.a_weighted_db), type: "scatter", mode: "lines", name: "A-weighted transfer gain", line: { color: INK, width: 2 } }]}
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
