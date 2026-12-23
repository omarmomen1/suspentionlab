"use client";

import React, { useState, useEffect } from "react";
import PlanGate from "../../components/PlanGate";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Award,
  Calendar,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Compass,
  FileCheck,
  FileText,
  Filter,
  GitBranch,
  GitCommit,
  Layers,
  Lock,
  RefreshCw,
  Scale,
  ShieldCheck,
  Sliders,
  Sparkles,
  TrendingDown,
  TrendingUp,
  User,
  Zap,
} from "lucide-react";
import Link from "next/link";
import StudioShell, { CockpitNumber } from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import PanelDeck, { usePanelDeck } from "../../components/records/PanelDeck";
import { useWorkspace } from "../../contexts/WorkspaceContext";
import {
  TimelineDecisionApi,
  TimelineEventData,
  EventComparisonReport,
  EngineeringDecisionData,
} from "../../lib/api_client";
import { TIMELINE_PANELS as PANELS, TIMELINE_INVENTORY as INVENTORY } from "./inventory";

const EVENT_TYPE_LABELS: Record<string, string> = {
  vehicle_change: "Vehicle Config",
  setup_change: "Setup Delta",
  telemetry_session: "Telemetry DAQ",
  calibration: "Calibration",
  simulation: "Forward Sim",
  optimization: "Pareto Opt",
  validation: "Holdout V&V",
  report: "CAE Report",
  approval: "HMAC Sign-off",
  track_session: "Track Session",
  engineering_decision: "Decision Record",
};

/**
 * The API answers failures with an RFC 7807 body. A page must never print that at a reader, so
 * the detail sentence is pulled out of the JSON and the rest is dropped.
 */
function humanError(raw: string): string {
  return raw
    .split(" | ")
    .map((part) => {
      const detail = part.match(/"detail"\s*:\s*"([^"]+)"/)?.[1];
      const head = part.split(":")[0]?.trim();
      const body = (detail ?? "").replace(/\s*Upgrade at \/pricing to unlock it\.?/i, "").trim();
      if (body) return head ? `${head}: ${body}` : body;
      return part.replace(/\s*:\s*\{[\s\S]*$/, "").trim() || "request failed";
    })
    .join(" · ");
}

/** True when the only thing standing in the way is the plan, which a plan gate should say. */
function needsPlan(raw: string): boolean {
  return /requires the [A-Z]+ plan/i.test(raw);
}

const LIME = "text-signal";
const pill = (ok: boolean) =>
  ok ? "border-signal/40 bg-signal/10 text-signal" : "border-hairline bg-carbon text-gray-300";

export default function TimelinePage() {
  const { vehicle } = useWorkspace();

  const layers = useStudioLayers("timeline");
  const deck = usePanelDeck(layers, PANELS);
  const [loading, setLoading] = useState(true);

  // Timeline events state
  const [events, setEvents] = useState<TimelineEventData[]>([]);
  const [selectedEventType, setSelectedEventType] = useState<string>("all");
  const [expandedEventId, setExpandedEventId] = useState<string | null>(null);

  // Compare mode state
  const [compareEventA, setCompareEventA] = useState<string>("");
  const [compareEventB, setCompareEventB] = useState<string>("");
  const [comparisonReport, setComparisonReport] = useState<EventComparisonReport | null>(null);
  const [loadingCompare, setLoadingCompare] = useState(false);

  // Decisions state
  const [decisions, setDecisions] = useState<EngineeringDecisionData[]>([]);
  const [selectedDecision, setSelectedDecision] = useState<EngineeringDecisionData | null>(null);
  const [signingDecisionId, setSigningDecisionId] = useState<string | null>(null);
  const [approverName, setApproverName] = useState("");
  const [approverRole, setApproverRole] = useState("");
  const [approvalNotes, setApprovalNotes] = useState("");
  const [isSubmittingApproval, setIsSubmittingApproval] = useState(false);

  const [loadError, setLoadError] = useState<string | null>(null);
  const [planRequired, setPlanRequired] = useState(false);
  const loadData = async () => {
    setLoading(true);
    setLoadError(null);
    const errs: string[] = [];
    try {
      const carRef = vehicle?.name || vehicle?.id || "UNASSIGNED-VEHICLE";
      // The timeline endpoint returns every event for the account and ignores event_type, so the
      // type filter is applied here. Events and decisions load independently.
      const [eventsRes, decisionsRes] = await Promise.allSettled([
        TimelineDecisionApi.listEvents({ vehicle_ref: carRef }),
        TimelineDecisionApi.listDecisions({ vehicle_ref: carRef }),
      ]);
      if (eventsRes.status === "fulfilled") {
        const evs = eventsRes.value.events || [];
        setEvents(evs);
        if (evs.length >= 2) {
          setCompareEventA(evs[evs.length - 2].id);
          setCompareEventB(evs[evs.length - 1].id);
        }
      } else {
        setEvents([]);
        errs.push(`Timeline events: ${(eventsRes.reason as any)?.message || "request failed"}`);
      }
      if (decisionsRes.status === "fulfilled") {
        const ds = decisionsRes.value.decisions || [];
        setDecisions(ds);
        if (ds.length > 0) setSelectedDecision((cur) => cur ?? ds[0]);
      } else {
        setDecisions([]);
        errs.push(`Decisions: ${(decisionsRes.reason as any)?.message || "request failed"}`);
      }
    } catch (err: any) {
      errs.push(err?.message || "request failed");
    } finally {
      const joined = errs.length ? errs.join(" | ") : null;
      setLoadError(joined);
      setPlanRequired(joined ? needsPlan(joined) : false);
      setLoading(false);
    }
  };

  const executeComparison = async () => {
    if (!compareEventA || !compareEventB) return;
    setLoadingCompare(true);
    try {
      const rep = await TimelineDecisionApi.compareEvents(compareEventA, compareEventB);
      setComparisonReport(rep);
    } catch (err) {
      console.error("Failed to compare events:", err);
    } finally {
      setLoadingCompare(false);
    }
  };

  const handleApproveDecision = async (decisionId: string) => {
    setIsSubmittingApproval(true);
    try {
      const updated = await TimelineDecisionApi.approveDecision(decisionId, {
        approver_name: approverName,
        approver_role: approverRole.trim() || undefined,
        notes: approvalNotes,
      });
      setSigningDecisionId(null);
      setSelectedDecision(updated);
      await loadData();
    } catch (err) {
      console.error("Failed to approve decision:", err);
    } finally {
      setIsSubmittingApproval(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [vehicle?.id]);

  const shownEvents = selectedEventType === "all" ? events : events.filter((e) => e.event_type === selectedEventType);
  const signed = decisions.filter((d) => d.status === "APPROVED").length;
  const typeCounts = events.reduce<Record<string, number>>((acc, e) => {
    acc[e.event_type] = (acc[e.event_type] ?? 0) + 1;
    return acc;
  }, {});
  const numbers: CockpitNumber[] = [
    { id: "timeline.number.events", label: "Events", value: String(events.length), tone: "plain" },
    { id: "timeline.number.decisions", label: "Decisions", value: String(decisions.length), tone: "plain" },
    { id: "timeline.number.signed", label: "Signed decisions", value: String(signed) },
  ];
  const col = Object.entries(typeCounts).map(([k, n]) => ({ label: EVENT_TYPE_LABELS[k] ?? k, value: String(n) }));
  const sel = "w-full rounded border border-hairline bg-carbon p-2 font-mono text-xs text-white focus:border-signal focus:outline-none";
  const box = "rounded border border-hairline bg-carbon p-2";
  const label = "text-xs font-mono uppercase text-gray-400";
  const th = "px-3 py-2";

  const feedPanel = (
    <div>
      <div className="mb-3 text-xs text-gray-400 font-mono">Displaying <strong className="text-white">{shownEvents.length}</strong> of {events.length} authenticated events</div>
      {planRequired ? (
        <div className="mb-3">
          <PlanGate required="ENTERPRISE" feature="Engineering history and decision records">
            <span />
          </PlanGate>
        </div>
      ) : loadError ? (
        <p role="alert" className="mb-3 rounded border border-red-500/40 bg-panel p-2 text-xs text-red-300">Could not load: {humanError(loadError)}</p>
      ) : null}
      {shownEvents.length === 0 && !loading && !planRequired && !loadError && <p className="text-xs text-gray-400">No events recorded.</p>}
      <div className="relative space-y-4 pl-6 before:absolute before:bottom-3 before:left-2.5 before:top-3 before:w-0.5 before:bg-white/10">
        {shownEvents.map((ev) => {
          const isExpanded = expandedEventId === ev.id;
          return (
            <div key={ev.id} className="relative">
              <div className="absolute -left-6 top-4 h-3.5 w-3.5 rounded-full border-2 border-signal bg-carbon" />
              <div className="space-y-3 rounded border border-hairline bg-carbon p-4">
                <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded border border-hairline px-2 py-0.5 font-mono text-xs font-semibold uppercase text-gray-200">{EVENT_TYPE_LABELS[ev.event_type] ?? ev.event_type}</span>
                    {ev.timestamp && <span className="font-mono text-xs text-gray-400">{new Date(ev.timestamp).toLocaleString()}</span>}
                    {ev.author && <span className="flex items-center gap-1 font-mono text-xs text-signal"><User className="h-3 w-3" />{ev.author}</span>}
                  </div>
                  <div className="flex items-center gap-2">
                    {ev.approval_status && (
                      <span className={`rounded border px-2 py-0.5 font-mono text-xs font-bold uppercase ${pill(ev.approval_status === "APPROVED" || ev.approval_status === "VALIDATED")}`}>{ev.approval_status}</span>
                    )}
                    <button aria-label={isExpanded ? "Collapse event" : "Expand event"} onClick={() => setExpandedEventId(isExpanded ? null : ev.id)} className="rounded p-1 text-gray-400 hover:text-white">
                      {isExpanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                    </button>
                  </div>
                </div>
                <div>
                  <h3 className="text-sm font-bold text-white">{ev.title}</h3>
                  {ev.description && <p className="mt-1 text-xs text-gray-300">{ev.description}</p>}
                </div>
                {ev.parameter_changes && ev.parameter_changes.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {ev.parameter_changes.map((pc, i) => (
                      <span key={i} className="rounded border border-hairline bg-panel px-2 py-0.5 font-mono text-xs text-gray-300">
                        <strong>{pc.parameter}:</strong> {pc.before} &rarr; {pc.after} ({pc.delta > 0 ? "+" : ""}{pc.delta} {pc.unit})
                      </span>
                    ))}
                  </div>
                )}
                {isExpanded && (
                  <div className="space-y-4 border-t border-hairline pt-4 font-mono text-xs">
                    {ev.engineering_effects && ev.engineering_effects.length > 0 && (
                      <div className="space-y-1">
                        <span className={label}>Engineering effects</span>
                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                          {ev.engineering_effects.map((ef, i) => (
                            <div key={i} className={`${box} flex items-center justify-between`}>
                              <span className="text-gray-300">{ef.metric}</span>
                              <span className={ef.beneficial ? `${LIME} font-bold` : "text-gray-400"}>{ef.before} &rarr; {ef.after} {ef.unit}</span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                    {ev.validation_effects && (
                      <div className={`${box} flex items-center justify-between`}>
                        <div className="space-y-0.5">
                          <span className={label}>Empirical validation</span>
                          <div className="text-gray-200">Holdout R&sup2;: <strong className={LIME}>{ev.validation_effects.holdout_r2}</strong> &bull; Overall R&sup2;: <strong>{ev.validation_effects.overall_r2}</strong></div>
                        </div>
                        <span className={`rounded border px-2 py-0.5 font-bold ${pill(true)}`}>{ev.validation_effects.status}</span>
                      </div>
                    )}
                    {ev.decision_consequences && ev.decision_consequences.length > 0 && (
                      <div className="space-y-1">
                        <span className={label}>Consequences and downstream impact</span>
                        <ul className="list-disc space-y-0.5 pl-4 text-gray-300">{ev.decision_consequences.map((c, i) => <li key={i}>{c}</li>)}</ul>
                      </div>
                    )}
                    <div className="flex flex-col gap-1 pt-2 text-gray-400 sm:flex-row sm:justify-between">
                      {ev.provenance_hash && <span className="break-all">SHA-256 fingerprint: <span className="text-signal">{ev.provenance_hash}</span></span>}
                      {ev.model_version && <span>Model: {ev.model_version}</span>}
                    </div>
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );

  const rawDiffs: any[] = comparisonReport ? (comparisonReport.parameter_deltas || comparisonReport.parameter_diffs || []) : [];
  const comparePanel = (
    <div className="space-y-4">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h3 className="flex items-center gap-2 text-sm font-bold text-white"><Scale className="h-4 w-4 text-signal" />Comparative diff engine: &ldquo;What changed?&rdquo;</h3>
          <p className="mt-0.5 text-xs text-gray-400">Select any two timeline events to perform side-by-side delta verification.</p>
        </div>
        <button onClick={executeComparison} disabled={loadingCompare || !compareEventA || !compareEventB}
          className="inline-flex shrink-0 items-center gap-2 rounded bg-signal px-3 py-1.5 text-xs font-bold text-carbon hover:brightness-110 disabled:opacity-40">
          <RefreshCw className={`h-3.5 w-3.5 ${loadingCompare ? "animate-spin" : ""}`} />Execute diff analysis
        </button>
      </div>
      {events.length < 2 && <p className="text-xs text-gray-400">At least two events are needed to compare.</p>}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {[["Baseline event (A)", compareEventA, setCompareEventA], ["Comparison event (B)", compareEventB, setCompareEventB]].map(([t, v, set]: any) => (
          <div key={t} className="space-y-1">
            <label className={label}>{t}</label>
            <select value={v} onChange={(e) => set(e.target.value)} className={sel}>
              {events.map((e) => <option key={e.id} value={e.id}>{e.title} ({e.event_type})</option>)}
            </select>
          </div>
        ))}
      </div>
      {comparisonReport && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 font-mono text-xs sm:grid-cols-2">
            {[["Event A (baseline)", comparisonReport.event_a], ["Event B (candidate)", comparisonReport.event_b]].map(([t, e]: any) => (
              <div key={t} className="space-y-1 rounded border border-hairline bg-carbon p-3">
                <span className="font-bold uppercase text-signal">{t}</span>
                <div className="font-sans text-sm font-bold text-white">{e.title}</div>
                <div className="text-gray-400">{e.description}</div>
              </div>
            ))}
          </div>
          <div>
            <h4 className="mb-2 flex items-center gap-2 font-mono text-xs font-bold uppercase tracking-wider text-gray-200"><Sliders className="h-4 w-4 text-signal" />Physical parameter deltas</h4>
            {rawDiffs.length === 0 ? (
              <p className="py-2 font-mono text-xs text-gray-400">No numeric setup parameter deltas recorded between these two events.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left font-mono text-xs">
                  <thead><tr className="border-b border-hairline uppercase text-gray-400">
                    <th className={th}>Parameter</th><th className={th}>Event A</th><th className={th}>Event B</th><th className={th}>Delta</th>
                  </tr></thead>
                  <tbody className="divide-y divide-white/5">
                    {rawDiffs.map((pd, i) => {
                      const valA = pd.a ?? pd.event_a_value;
                      const valB = pd.b ?? pd.event_b_value;
                      const delta = pd.delta ?? pd.delta_abs;
                      const unit = pd.unit || "";
                      return (
                        <tr key={i}>
                          <td className="px-3 py-2 font-sans font-medium text-white">{pd.parameter}</td>
                          <td className="px-3 py-2 text-gray-300">{valA !== undefined ? `${valA} ${unit}` : ""}</td>
                          <td className="px-3 py-2 text-gray-300">{valB !== undefined ? `${valB} ${unit}` : ""}</td>
                          <td className="px-3 py-2 font-bold text-signal">
                            {delta !== undefined ? `${delta > 0 ? "+" : ""}${delta} ${unit}` : ""}
                            {pd.delta_pct !== undefined ? ` (${pd.delta_pct > 0 ? "+" : ""}${pd.delta_pct}%)` : ""}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
          <div>
            <h4 className="mb-2 flex items-center gap-2 font-mono text-xs font-bold uppercase tracking-wider text-gray-200"><Activity className="h-4 w-4 text-signal" />Engineering performance consequences</h4>
            {Array.isArray(comparisonReport.engineering_effects) && comparisonReport.engineering_effects.length > 0 ? (
              <div className="space-y-2">
                {comparisonReport.engineering_effects.map((eff, i) => (
                  <div key={i} className={`${box} flex items-center gap-2 font-mono text-xs text-gray-200`}><CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-signal" /><span>{eff}</span></div>
                ))}
                {(comparisonReport.decision_consequences || []).map((cons, i) => (
                  <div key={`cons-${i}`} className={`${box} flex items-center gap-2 font-mono text-xs text-gray-200`}><ArrowRight className="h-3.5 w-3.5 shrink-0 text-signal" /><span>{cons}</span></div>
                ))}
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {(comparisonReport.engineering_effect_deltas || []).map((ef, i) => (
                  <div key={i} className={`${box} space-y-1`}>
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-semibold text-white">{ef.metric}</span>
                      <span className={`rounded border px-2 py-0.5 font-mono font-bold ${pill(!!ef.beneficial)}`}>{ef.delta > 0 ? `+${ef.delta}` : ef.delta} {ef.unit}</span>
                    </div>
                    <div className="flex justify-between font-mono text-xs text-gray-400"><span>A: {ef.a} {ef.unit}</span><span>B: {ef.b} {ef.unit}</span></div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );

  const ctx = selectedDecision?.context_data as Record<string, any> | undefined;
  const ctxItems = [["Track", ctx?.track], ["Speed band", ctx?.speed_band], ["Weather / ambient", ctx?.weather], ["Tire compound", ctx?.tire_compound]].filter(([, v]) => v);
  const opt: any = selectedDecision?.selected_option;
  const optName = opt && typeof opt === "object" ? (opt.name || opt.label || opt.title || opt.id || JSON.stringify(opt)) : opt != null ? String(opt) : "";
  const decisionsPanel = (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
      <div className="space-y-2 lg:col-span-1">
        <span className={label}>Decision records ({decisions.length})</span>
        {decisions.length === 0 && !loading && <p className="text-xs text-gray-400">No decision records for this vehicle.</p>}
        {decisions.map((d) => (
          <button key={d.id} onClick={() => setSelectedDecision(d)}
            className={`block w-full space-y-1 rounded border p-3 text-left ${selectedDecision?.id === d.id ? "border-signal bg-signal/10" : "border-hairline bg-carbon hover:border-gray-500"}`}>
            <div className="flex items-center justify-between">
              <span className="font-mono text-xs font-bold text-signal">{d.decision_id_display}</span>
              <span className={`rounded border px-2 py-0.5 font-mono text-xs font-bold uppercase ${pill(d.status === "APPROVED" || d.status === "VALIDATED")}`}>{d.status}</span>
            </div>
            <h4 className="line-clamp-1 text-sm font-bold text-white">{d.title}</h4>
            <p className="line-clamp-2 text-xs text-gray-400">{d.question}</p>
          </button>
        ))}
      </div>
      <div className="lg:col-span-2">
        {selectedDecision ? (
          <div className="space-y-4 rounded border border-hairline bg-carbon p-4">
            <div className="flex flex-col justify-between gap-3 border-b border-hairline pb-3 sm:flex-row sm:items-center">
              <div>
                <div className="flex items-center gap-2 font-mono text-xs"><span className="font-bold text-signal">{selectedDecision.decision_id_display}</span><span className="text-gray-400">{selectedDecision.vehicle_ref}</span></div>
                <h3 className="mt-1 text-lg font-extrabold text-white">{selectedDecision.title}</h3>
              </div>
              <div className="flex items-center gap-3">
                <span className={`rounded border px-3 py-1 font-mono text-xs font-bold uppercase ${pill(selectedDecision.status === "APPROVED")}`}>{selectedDecision.status}</span>
                {selectedDecision.status !== "APPROVED" && (
                  <button onClick={() => setSigningDecisionId(selectedDecision.id)} className="inline-flex items-center gap-1.5 rounded bg-signal px-3 py-1.5 text-xs font-bold text-carbon hover:brightness-110">
                    <Lock className="h-3.5 w-3.5" />Sign decision (HMAC)
                  </button>
                )}
              </div>
            </div>
            <div className="space-y-1 rounded border border-hairline bg-panel p-3">
              <span className="font-mono text-xs font-bold uppercase text-signal">The engineering question</span>
              <p className="text-sm font-semibold italic text-white">&ldquo;{selectedDecision.question}&rdquo;</p>
            </div>
            {ctxItems.length > 0 && (
              <div className="space-y-2">
                <span className={label}>Context and operating conditions</span>
                <div className="grid grid-cols-2 gap-2 font-mono text-xs sm:grid-cols-4">
                  {ctxItems.map(([k, v]) => (
                    <div key={k as string} className={box}><span className="text-gray-400">{k}:</span><div className="font-bold text-gray-100">{String(v)}</div></div>
                  ))}
                </div>
              </div>
            )}
            {(optName || selectedDecision.engineering_reason) && (
              <div className="space-y-1 rounded border border-signal/50 bg-panel p-3">
                <span className="font-mono text-xs font-bold uppercase text-signal">Selected decision option</span>
                {optName && <div className="text-sm font-bold text-white">{optName}</div>}
                {selectedDecision.engineering_reason && <p className="text-xs text-gray-300">{selectedDecision.engineering_reason}</p>}
              </div>
            )}
            <div className="space-y-2">
              <span className={label}>Three pillars of physical evidence</span>
              <div className="grid grid-cols-1 gap-3 font-mono text-xs sm:grid-cols-3">
                <div className={`${box} space-y-1`}><span className="font-bold uppercase text-gray-200">1. Simulation evidence</span><div className="text-gray-300">{selectedDecision.simulation_evidence?.summary || <span className="italic text-gray-400">No simulation evidence summary available.</span>}</div></div>
                <div className={`${box} space-y-1`}><span className="font-bold uppercase text-gray-200">2. Telemetry evidence</span><div className="text-gray-300">{selectedDecision.telemetry_evidence?.summary || <span className="italic text-gray-400">No telemetry evidence summary available.</span>}</div></div>
                <div className={`${box} space-y-1`}><span className="font-bold uppercase text-gray-200">3. Holdout validation</span><div className="text-gray-300">{selectedDecision.validation_evidence?.holdout_r2 != null ? <>Holdout R&sup2;: <strong className={LIME}>{selectedDecision.validation_evidence.holdout_r2}</strong> without leakage.</> : <span className="italic text-gray-400">No holdout validation data available.</span>}</div></div>
              </div>
            </div>
            {selectedDecision.status === "APPROVED" && selectedDecision.approval_signature_hmac && (
              <div className="space-y-2 rounded border border-signal/50 bg-panel p-3 font-mono text-xs">
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 font-bold uppercase text-signal"><ShieldCheck className="h-4 w-4" />Cryptographic sign-off active</span>
                  <span className="text-gray-400">{selectedDecision.approved_at}</span>
                </div>
                <div className="text-gray-300">Signed by: <strong>{selectedDecision.approved_by}</strong> ({selectedDecision.approver_role})</div>
                <div className="break-all rounded border border-hairline bg-black/60 p-2 text-gray-400">HMAC-SHA256: <span className="text-signal">{selectedDecision.approval_signature_hmac}</span></div>
              </div>
            )}
          </div>
        ) : (
          <div className="rounded border border-hairline bg-carbon p-8 text-center text-xs text-gray-400">Select a decision record to view complete evidence and cryptographic sign-off.</div>
        )}
      </div>
    </div>
  );

  return (
    <StudioShell
      pageId="timeline"
      title="Engineering History and Decision Records"
      subtitle="Immutable audit trail connecting setup evolutions, telemetry validation, and engineering decisions. HMAC-SHA256 signed."
      status={loading ? { label: "Loading", tone: "idle" } : loadError ? { label: "Load failed", tone: "bad" } : { label: `${events.length} events`, tone: "idle" }}
      numbers={numbers}
      primaryAction={{ label: "Refresh history", onClick: loadData, loading }}
      secondaryActions={
        <button onClick={() => { deck.show("timeline.panel.compare"); if (!comparisonReport && events.length >= 2) executeComparison(); }}
          className="inline-flex items-center gap-1.5 rounded border border-hairline px-2.5 py-1 text-xs font-semibold text-gray-200 hover:text-signal">
          <Scale size={12} /> What changed?
        </button>
      }
      leftCards={
        <StudioCard title="Filter" testId="timeline-filter">
          <label className="mb-1 flex items-center gap-1.5 text-xs text-gray-400"><Filter className="h-3.5 w-3.5" />Event type</label>
          <select value={selectedEventType} onChange={(e) => setSelectedEventType(e.target.value)} className={sel}>
            <option value="all">All 11 event categories</option>
            <option value="vehicle_change">Vehicle Config Changes</option>
            <option value="setup_change">Setup Deltas</option>
            <option value="telemetry_session">Telemetry Sessions</option>
            <option value="calibration">Calibrations</option>
            <option value="simulation">Simulations</option>
            <option value="optimization">Optimizations</option>
            <option value="validation">Holdout Validations</option>
            <option value="track_session">Track Sessions</option>
            <option value="engineering_decision">Engineering Decisions</option>
            <option value="approval">HMAC Approvals</option>
          </select>
        </StudioCard>
      }
      numbersColumn={col.length ? { rows: col, title: "Events by type" } : undefined}
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      inventory={INVENTORY}
    >
      <PanelDeck
        layers={layers}
        deck={deck}
        panels={[
          { item: PANELS[0], body: feedPanel },
          { item: PANELS[1], body: comparePanel },
          { item: PANELS[2], body: decisionsPanel },
        ]}
      />
      {signingDecisionId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4">
          <div className="w-full max-w-lg space-y-4 rounded border border-hairline bg-panel p-6">
            <div className="flex items-center justify-between border-b border-hairline pb-3">
              <div className="flex items-center gap-2"><Lock className="h-5 w-5 text-signal" /><h3 className="text-lg font-bold text-white">Cryptographic decision sign-off</h3></div>
              <button onClick={() => setSigningDecisionId(null)} className="font-mono text-xs text-gray-400 hover:text-white">Cancel</button>
            </div>
            <div className="space-y-3 font-mono text-xs">
              <div><label className="mb-1 block text-gray-400">Approver full name</label><input type="text" value={approverName} onChange={(e) => setApproverName(e.target.value)} className={sel} /></div>
              <div><label className="mb-1 block text-gray-400">Engineering role / title</label><input type="text" value={approverRole} onChange={(e) => setApproverRole(e.target.value)} className={sel} /></div>
              <div><label className="mb-1 block text-gray-400">Engineering rationale and notes</label><textarea rows={3} value={approvalNotes} onChange={(e) => setApprovalNotes(e.target.value)} className={sel} /></div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button onClick={() => setSigningDecisionId(null)} className="rounded border border-hairline px-3 py-1.5 font-mono text-xs text-gray-300">Cancel</button>
              <button onClick={() => handleApproveDecision(signingDecisionId)} disabled={isSubmittingApproval}
                className="inline-flex items-center gap-1.5 rounded bg-signal px-4 py-2 text-xs font-bold text-carbon hover:brightness-110 disabled:opacity-50">
                <ShieldCheck className="h-4 w-4" />{isSubmittingApproval ? "Generating HMAC..." : "Apply HMAC-SHA256 signature"}
              </button>
            </div>
          </div>
        </div>
      )}
    </StudioShell>
  );
}
