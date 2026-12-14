"use client";

import React from "react";
import { X, Info, ShieldCheck, Cpu, ArrowDown, Database, Hash, AlertTriangle } from "lucide-react";
import EvidenceBadge from "./EvidenceBadge";

export interface ProvenanceChainStep {
  title: string;
  detail: string;
  type?: "source" | "model" | "setup" | "simulation" | "calculation" | "result";
}

export interface ProvenanceData {
  result: string | number | null;
  resultUnit?: string;
  source: string | null;
  inputs?: Record<string, string | number>;
  method: string | null;
  modelVersion: string | null;
  solver: string | null;
  backend: string | null;
  validation: string | null;
  confidence?: number | string | null;
  limitations?: string[];
  chain?: ProvenanceChainStep[];
  canonicalHash?: string;
}

/**
 * A provenance field is either what the payload said or the words "not reported".
 *
 * Every line in this popover reads as an audit trail, so a typed-in solver, backend or confidence
 * is a claim nobody can check. Six tiles on the command center used to fill these slots with
 * string literals - "DAQ-v4.1", "Fortran SLSQP Core", four invented confidences - and each one
 * read as if it had been read from the run. A slot the payload does not fill now says so.
 */
function shown(value: string | number | null | undefined) {
  return value === null || value === undefined || value === "" ? (
    <span className="font-normal text-gray-500">not reported</span>
  ) : (
    value
  );
}

interface ProvenancePopoverProps {
  isOpen: boolean;
  onClose: () => void;
  title: string;
  data?: ProvenanceData | null;
}

export default function ProvenancePopover({
  isOpen,
  onClose,
  title,
  data,
}: ProvenancePopoverProps) {
  if (!isOpen) return null;

  const hasEvidence = Boolean(data);

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="provenance-title"
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm animate-in fade-in duration-150"
    >
      <div className="bg-[#111116] border border-white/10 rounded-2xl max-w-2xl w-full p-6 shadow-2xl relative text-white max-h-[90vh] overflow-y-auto custom-scrollbar">
        {/* Header */}
        <div className="flex items-start justify-between gap-4 pb-4 border-b border-white/10 mb-4">
          <div>
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-signal mb-1 font-mono">
              <Info size={14} />
              Mathematical & Causal Provenance [WHY?]
            </div>
            <h3 id="provenance-title" className="text-xl font-extrabold text-white">
              {title}
            </h3>
          </div>
          <button
            onClick={onClose}
            aria-label="Close dialog"
            className="p-1.5 rounded-lg bg-white/5 hover:bg-white/10 text-gray-400 hover:text-white transition-colors shrink-0"
          >
            <X size={18} />
          </button>
        </div>

        {!hasEvidence ? (
          <div className="p-8 rounded-xl bg-black/30 border border-signal/30 text-center space-y-3 font-mono">
            <div className="w-12 h-12 rounded-full bg-black/30 text-signal flex items-center justify-center mx-auto">
              <AlertTriangle size={24} />
            </div>
            <h4 className="text-sm font-bold text-zinc-100 uppercase tracking-wider">
              EVIDENCE UNAVAILABLE
            </h4>
            <p className="text-xs text-gray-400 max-w-md mx-auto">
              No mathematical derivation, telemetry trace, or solver artifact was recorded for this value.
              In accordance with scientific integrity rules, unverified numbers cannot be verified.
            </p>
          </div>
        ) : (
          <div className="space-y-5 text-xs font-mono">
            {/* Causal Chain Timeline */}
            {Array.isArray(data?.chain) && data.chain.length > 0 && (
              <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.08]">
                <div className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-3 font-sans">
                  Physical Causal Chain
                </div>
                <div className="space-y-2">
                  {data.chain.map((step, idx) => (
                    <React.Fragment key={idx}>
                      <div className="p-2.5 rounded-lg bg-black/40 border border-white/5 flex items-center justify-between">
                        <div>
                          <div className="font-bold text-white text-xs">{step.title}</div>
                          <div className="text-xs text-gray-400">{step.detail}</div>
                        </div>
                        <span className="text-xs px-1.5 py-0.5 rounded bg-white/5 text-signal uppercase">
                          Step {idx + 1}
                        </span>
                      </div>
                      {idx < data!.chain!.length - 1 && (
                        <div className="flex justify-center py-0.5 text-zinc-300">
                          <ArrowDown size={14} />
                        </div>
                      )}
                    </React.Fragment>
                  ))}
                </div>
              </div>
            )}

            {/* Structured Table: Result, Source, Method, Solver, Backend, Validation */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {/* Result */}
              <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                <div className="text-zinc-400 text-xs uppercase font-bold">RESULT</div>
                <div className="text-lg font-extrabold text-signal mt-0.5">
                  {shown(data!.result)}{" "}
                  {data!.resultUnit && <span className="text-xs text-gray-400 font-normal">{data!.resultUnit}</span>}
                </div>
              </div>

              {/* Source */}
              <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                <div className="text-zinc-400 text-xs uppercase font-bold flex items-center gap-1">
                  <Database size={12} /> SOURCE
                </div>
                <div className="text-white font-semibold mt-0.5 truncate" title={typeof data!.source === "string" ? data!.source : undefined}>
                  {shown(data!.source)}
                </div>
              </div>

              {/* Method */}
              <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                <div className="text-zinc-400 text-xs uppercase font-bold">METHOD / FORMULATION</div>
                <div className="text-white font-semibold mt-0.5">{shown(data!.method)}</div>
              </div>

              {/* Model Version */}
              <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                <div className="text-zinc-400 text-xs uppercase font-bold">MODEL VERSION</div>
                <div className="text-signal font-semibold mt-0.5">{shown(data!.modelVersion)}</div>
              </div>

              {/* Solver & Backend */}
              <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                <div className="text-zinc-400 text-xs uppercase font-bold flex items-center gap-1">
                  <Cpu size={12} /> SOLVER & BACKEND
                </div>
                <div className="text-white font-semibold mt-0.5">{shown(data!.solver)}</div>
                <div className="text-xs text-zinc-400">{shown(data!.backend)}</div>
              </div>

              {/* Validation & Confidence */}
              <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                <div className="text-zinc-400 text-xs uppercase font-bold flex items-center gap-1">
                  <ShieldCheck size={12} /> VALIDATION & CONFIDENCE
                </div>
                <div className="text-white font-semibold mt-0.5">{shown(data!.validation)}</div>
                {data!.confidence !== undefined && data!.confidence !== null && (
                  <div className="text-xs text-signal">Confidence: {data!.confidence}</div>
                )}
              </div>
            </div>

            {/* Inputs Snapshot */}
            {data!.inputs && Object.keys(data!.inputs).length > 0 && (
              <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.06]">
                <div className="text-zinc-400 text-xs uppercase font-bold mb-2">INPUT PARAMETERS</div>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                  {Object.entries(data!.inputs).map(([k, v]) => (
                    <div key={k} className="p-1.5 rounded bg-black/30 border border-white/5">
                      <span className="text-zinc-400">{k}:</span> <span className="text-white font-bold">{v}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Limitations */}
            {Array.isArray(data?.limitations) && data.limitations.length > 0 && (
              <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.06]">
                <div className="text-zinc-400 text-xs uppercase font-bold mb-1.5 flex items-center gap-1">
                  <AlertTriangle size={12} className="text-signal" /> KNOWN LIMITATIONS
                </div>
                <ul className="list-disc list-inside space-y-1 text-xs text-gray-300">
                  {data.limitations.map((lim, i) => (
                    <li key={i}>{lim}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Cryptographic Hash */}
            {data!.canonicalHash && (
              <div className="flex items-center justify-between text-xs text-zinc-400 pt-2 border-t border-white/5">
                <span className="flex items-center gap-1">
                  <Hash size={11} /> SHA-256 Provenance Hash:
                </span>
                <span className="font-mono text-gray-400">{data!.canonicalHash}</span>
              </div>
            )}
          </div>
        )}

        {/* Action Button */}
        <div className="mt-6 pt-4 border-t border-white/10 flex justify-end">
          <button
            onClick={onClose}
            className="px-5 py-2 rounded-xl bg-signal text-carbon font-bold text-xs hover:brightness-110 transition-colors font-mono"
          >
            Acknowledge Evidence
          </button>
        </div>
      </div>
    </div>
  );
}
