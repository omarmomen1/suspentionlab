"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import {
  ShieldCheck,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  Play,
  Download,
  FileText,
  Loader2,
  RefreshCw,
  Cpu,
  Layers,
  ChevronRight,
  ChevronDown,
  Info,
  ExternalLink,
} from "lucide-react";
import { VnApi, VnSuiteResponse, VnCaseResult } from "../../lib/api_client";
import { useAuth } from "../../contexts/AuthContext";
import StudioShell, { CockpitNumber } from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import VerdictRail from "../../components/v2/VerdictRail";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import PanelDeck, { usePanelDeck } from "../../components/records/PanelDeck";
import { item } from "../../components/records/items";

const PANELS = [
  item("vnv.panel.log", "Benchmark case log", "panel", 2),
  item("vnv.panel.models", "Cases by model", "panel", 2),
];
const INVENTORY = [
  item("vnv.number.total", "Total test cases", "number", 1),
  item("vnv.number.passed", "Passing cases", "number", 1),
  item("vnv.number.failed", "Failed cases", "number", 1),
  item("vnv.number.compliance", "Suite compliance", "number", 1),
  item("vnv.control.model", "Physics model filter", "control", 1),
  item("vnv.action.run", "Run V&V Suite", "action", 1),
  item("vnv.action.report", "Evidence Report", "action", 1),
  item("vnv.action.download", "Download Markdown (.md)", "action", 2),
  item("vnv.detail.empirical", "Empirical validation statement", "detail", 1),
  ...PANELS,
  item("vnv.detail.case", "Per-case explanation and provenance", "detail", 3),
];

export default function VnVPage() {
  const { user, fetchWithAuth } = useAuth();
  const [suite, setSuite] = useState<VnSuiteResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [modelFilter, setModelFilter] = useState<string>("all");
  const [reportMarkdown, setReportMarkdown] = useState<string | null>(null);
  const [showMarkdownModal, setShowMarkdownModal] = useState(false);
  const [expandedCase, setExpandedCase] = useState<string | null>(null);
  const [runAt, setRunAt] = useState<string | null>(null);
  const layers = useStudioLayers("vnv");
  const deck = usePanelDeck(layers, PANELS);

  const runVnSuite = async () => {
    setLoading(true);
    setError(null);
    try {
      const filter = modelFilter === "all" ? undefined : modelFilter;
      const url = filter ? `/api/v1/vnv/run?model=${encodeURIComponent(filter)}` : "/api/v1/vnv/run";
      let resData: VnSuiteResponse;
      if (fetchWithAuth) {
        const res = await fetchWithAuth(url);
        if (res.ok) {
          resData = await res.json();
        } else {
          resData = await VnApi.runVnSuite(filter);
        }
      } else {
        resData = await VnApi.runVnSuite(filter);
      }
      setSuite(resData);
      setRunAt(new Date().toISOString().slice(0, 16).replace("T", " "));
    } catch (err: any) {
      console.error("V&V Suite Execution Error:", err);
      setError(err.message || "Failed to execute V&V suite. Ensure Enterprise plan or admin credentials.");
    } finally {
      setLoading(false);
    }
  };

  const fetchMarkdownReport = async () => {
    try {
      let md = "";
      if (fetchWithAuth) {
        const res = await fetchWithAuth("/api/v1/vnv/report");
        if (res.ok) {
          md = await res.text();
        } else {
          md = await VnApi.getVnReport();
        }
      } else {
        md = await VnApi.getVnReport();
      }
      setReportMarkdown(md);
      setShowMarkdownModal(true);
    } catch (err: any) {
      console.error("Failed to load V&V markdown evidence report:", err);
      setError("Failed to load V&V evidence report: " + (err.message || "Unauthorized"));
    }
  };

  useEffect(() => {
    runVnSuite();
  }, [modelFilter]);

  const filteredCases = suite?.cases || [];
  const sm = suite?.summary;
  const tolOf = (c: VnCaseResult) => (typeof c.tolerance === "number" ? c.tolerance * 100 : null);
  const byModel = filteredCases.reduce<Record<string, { n: number; fail: number }>>((acc, c) => {
    const k = c.model || "unspecified";
    acc[k] = acc[k] ?? { n: 0, fail: 0 };
    acc[k].n += 1;
    if (c.status !== "PASS") acc[k].fail += 1;
    return acc;
  }, {});

  const numbers: CockpitNumber[] = sm ? [
    { id: "vnv.number.total", label: "Total test cases", value: String(sm.total), tone: "plain" },
    { id: "vnv.number.passed", label: "Passing cases", value: String(sm.passed) },
    { id: "vnv.number.failed", label: "Failed cases", value: String(sm.failed), tone: sm.failed > 0 ? "bad" : "plain" },
    { id: "vnv.number.compliance", label: "Suite compliance", value: sm.all_passed ? "analytical suite passed" : "requires review", tone: sm.all_passed ? "ok" : "plain" },
  ] : [];
  const rows = Object.entries(byModel).map(([label, v]) => ({ label, value: `${v.n - v.fail} / ${v.n}`, unit: "pass" }));

  const logPanel = (
    <div className="overflow-x-auto">
      <div className="mb-2 flex items-center justify-between gap-2 text-xs text-gray-400">
        <span className="flex items-center gap-2 font-semibold text-white"><Cpu size={14} className="text-signal" /> Benchmark Case Execution Log</span>
        <span className="font-mono">Showing {filteredCases.length} benchmark tests</span>
      </div>
      <table className="w-full text-left font-mono text-xs">
        <thead className="border-b border-hairline text-xs uppercase tracking-wider text-gray-400">
          <tr>
            <th className="px-3 py-2">Test Case</th>
            <th className="px-3 py-2">Model & Solver</th>
            <th className="px-3 py-2 text-right">Target Tol.</th>
            <th className="px-3 py-2 text-right">Discrepancy</th>
            <th className="px-3 py-2 text-center">Status</th>
            <th className="px-3 py-2 text-right">Provenance</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-white/5">
          {loading ? (
            <tr><td colSpan={6} className="py-10 text-center text-zinc-400"><Loader2 size={22} className="mx-auto mb-2 animate-spin text-signal" />Executing mathematical verification benchmarks...</td></tr>
          ) : filteredCases.length === 0 ? (
            <tr><td colSpan={6} className="py-10 text-center text-zinc-400">No test cases found for the selected model filter.</td></tr>
          ) : (
            filteredCases.map((c, idx) => {
              const tol = tolOf(c);
              const open = expandedCase === c.name;
              return (
                <React.Fragment key={idx}>
                  <tr onClick={() => setExpandedCase(open ? null : c.name)} className="cursor-pointer hover:bg-white/[0.03]">
                    <td className="px-3 py-2 font-semibold text-white">
                      <span className="flex items-center gap-2"><ChevronDown size={13} className={`text-zinc-400 transition-transform ${open ? "rotate-180" : ""}`} />{c.name}</span>
                    </td>
                    <td className="px-3 py-2 text-gray-400"><div>{c.model}</div>{c.solver ? <div className="text-xs text-zinc-300">{c.solver}</div> : null}</td>
                    <td className="px-3 py-2 text-right text-gray-400">{tol !== null ? `±${tol.toFixed(2)}%` : null}</td>
                    <td className={`px-3 py-2 text-right font-bold ${tol !== null && Math.abs(c.discrepancy_pct) <= tol ? "text-signal" : "text-fault"}`}>
                      {c.discrepancy_pct >= 0 ? "+" : ""}{c.discrepancy_pct.toFixed(4)}%
                    </td>
                    <td className="px-3 py-2 text-center">
                      <span className={`rounded border px-2 py-0.5 text-xs font-bold ${c.status === "PASS" ? "border-signal/50 text-signal" : "border-fault/50 text-fault"}`}>{c.status}</span>
                    </td>
                    <td className="px-3 py-2 text-right text-xs text-zinc-400">
                      {c.provenance?.dataset ? <div>{c.provenance.dataset}</div> : null}
                      {c.provenance?.build ? <div className="text-zinc-300">{c.provenance.build}</div> : null}
                    </td>
                  </tr>
                  {open && (
                    <tr>
                      <td colSpan={6} className="px-6 py-3 text-xs text-gray-400">
                        <div className="space-y-1 rounded border border-hairline bg-carbon p-3">
                          <div className="flex items-center gap-1.5 font-bold text-white"><Info size={13} className="text-signal" />Engineering explanation and benchmark ground truth</div>
                          {c.explanation ? <p className="font-sans text-gray-300">{c.explanation}</p> : null}
                          <div className="flex flex-wrap gap-x-4 pt-1 text-xs text-zinc-400">
                            {c.provenance?.dataset ? <span>Dataset: {c.provenance.dataset}</span> : null}
                            {c.provenance?.date ? <span>Execution date: {c.provenance.date}</span> : null}
                            {c.provenance?.build ? <span>Software build: {c.provenance.build}</span> : null}
                          </div>
                        </div>
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );

  const panels = [
    { item: PANELS[0], body: logPanel },
    { item: PANELS[1], body: (
      <div className="overflow-x-auto">
        <table className="w-full max-w-xl text-left font-mono text-xs">
          <thead className="border-b border-hairline text-gray-400"><tr><th className="px-3 py-2">Model</th><th className="px-3 py-2 text-right">Cases</th><th className="px-3 py-2 text-right">Failed</th></tr></thead>
          <tbody className="divide-y divide-white/5">
            {Object.entries(byModel).map(([m, v]) => (<tr key={m} className="text-gray-200"><td className="px-3 py-1.5">{m}</td><td className="px-3 py-1.5 text-right">{v.n}</td><td className="px-3 py-1.5 text-right">{v.fail}</td></tr>))}
          </tbody>
        </table>
        {Object.keys(byModel).length === 0 && <p className="px-3 py-4 text-sm text-zinc-400">No cases loaded.</p>}
      </div>) },
  ];

  return (
    <StudioShell
      pageId="vnv"
      title="Verification and Validation Evidence"
      subtitle="Analytical verification of the models against closed-form solutions and conservation laws. Not validation against a measured vehicle."
      status={loading ? { label: "Running", tone: "idle" } : sm ? { label: sm.all_passed ? "Suite passed" : "Requires review", tone: sm.all_passed ? "ok" : "idle" } : { label: "Not run", tone: "idle" }}
      numbers={numbers}
      primaryAction={{ label: "Run V&V Suite", onClick: runVnSuite, loading }}
      secondaryActions={
        <>
          <select aria-label="Physics model" value={modelFilter} onChange={(e) => setModelFilter(e.target.value)}
            className="rounded border border-hairline bg-carbon px-2 py-1 font-mono text-xs text-gray-200 focus:border-signal focus:outline-none">
            <option value="all">All Physics Models</option>
            <option value="quarter_car">Quarter Car (2-DOF Ride)</option>
            <option value="half_car">Half Car (4-DOF Pitch/Heave)</option>
            <option value="full_car">Full Car (7-DOF Rig)</option>
            <option value="kinematics">Kinematics Solver</option>
            <option value="magic_formula">Pacejka MF5.2 Tire Model</option>
          </select>
          <button onClick={fetchMarkdownReport} className="inline-flex items-center gap-1.5 rounded border border-hairline px-2.5 py-1 text-xs font-semibold text-gray-200 hover:text-signal">
            <FileText size={12} /> Evidence Report
          </button>
        </>
      }
      leftCards={
        <>
          <VerdictRail
            status={loading ? "RUNNING" : sm ? (sm.all_passed ? "PASS" : sm.failed > 0 ? "FAIL" : "NOT_RUN") : "NOT_RUN"}
            statusLabel={sm ? (sm.all_passed ? "Analytical suite passed" : "Requires review") : undefined}
            heroes={sm ? [{ label: "Passing", value: `${sm.passed} / ${sm.total}` }] : []}
          >
            <p className="text-xs text-gray-400">Verification against analytical references. It is not empirical validation.</p>
          </VerdictRail>
          <StudioCard title="Empirical validation" testId="vnv-empirical">
            <p className="text-xs text-gray-300">
              No measured-vehicle dyno or track dataset is bundled with this release, so nothing on this page is validated against a real car. To validate a model for your programme, upload MoTeC/AiM telemetry in the Telemetry studio and correlate it against the same run; the correlation result appears on the report as the empirical KPI.
            </p>
            <Link href="/telemetry" className="mt-2 inline-flex items-center gap-1 text-xs text-signal hover:underline">Open Telemetry studio <ExternalLink size={11} /></Link>
          </StudioCard>
        </>
      }
      numbersColumn={rows.length ? { rows, title: "Cases passing by model" } : undefined}
      footer={{ runAt, acceptance: sm ? (sm.all_passed ? "analytical suite passed" : null) : null }}
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      inventory={INVENTORY}
    >
      <div className="flex flex-col gap-3">
        {error && (
          <div role="alert" className="flex flex-col justify-between gap-3 rounded border border-signal/50 bg-panel p-3 text-xs text-gray-100 sm:flex-row sm:items-center">
            <div className="flex items-start gap-3">
              <AlertTriangle size={16} className="mt-0.5 shrink-0 text-signal" />
              <div><div className="font-bold">V&V Suite Execution Notice</div><div className="mt-0.5">{error}</div></div>
            </div>
            <div className="flex shrink-0 items-center gap-2">
              <button onClick={runVnSuite} className="inline-flex items-center gap-1.5 rounded bg-signal px-3 py-1.5 text-xs font-bold text-carbon hover:brightness-110"><RefreshCw size={12} />Retry Suite</button>
              <Link href="/auth/login?redirect=/vnv" className="rounded border border-hairline px-3 py-1.5 text-xs font-semibold text-white hover:text-signal">Log In / Restore Session</Link>
            </div>
          </div>
        )}
        <PanelDeck layers={layers} deck={deck} panels={panels} />
      </div>

      {showMarkdownModal && (
        <div role="dialog" aria-modal="true" aria-label="Evidence Report Modal" className="fixed inset-0 z-[110] flex items-center justify-center bg-black/80 p-4">
          <div className="relative flex max-h-[85vh] w-full max-w-4xl flex-col rounded border border-hairline bg-panel p-5 text-white">
            <div className="mb-4 flex items-center justify-between gap-3 border-b border-hairline pb-3">
              <div>
                <h2 className="flex items-center gap-2 text-base font-bold text-white"><FileText size={16} className="text-signal" />Evidence Report (Markdown), Internal Benchmark Suite</h2>
                <p className="text-sm text-zinc-300">Analytical benchmark verification log generated from repo regression cases.</p>
              </div>
              <button onClick={() => setShowMarkdownModal(false)} className="rounded border border-hairline px-3 py-1 text-xs font-bold hover:text-signal">Close</button>
            </div>
            <div className="custom-scrollbar flex-1 overflow-y-auto whitespace-pre-wrap rounded border border-hairline bg-carbon p-4 font-mono text-xs text-gray-300">{reportMarkdown}</div>
            <div className="mt-4 flex justify-end gap-3 border-t border-hairline pt-4">
              <button
                onClick={() => {
                  if (!reportMarkdown) return;
                  const blob = new Blob([reportMarkdown], { type: "text/markdown" });
                  const url = URL.createObjectURL(blob);
                  const a = document.createElement("a");
                  a.href = url;
                  a.download = `SuspensionLab_VnV_Evidence_Report_${Date.now()}.md`;
                  a.click();
                }}
                className="flex items-center gap-1.5 rounded bg-signal px-4 py-2 text-xs font-bold text-carbon hover:brightness-110"
              ><Download size={13} />Download Markdown (.md)</button>
            </div>
          </div>
        </div>
      )}
    </StudioShell>
  );
}
