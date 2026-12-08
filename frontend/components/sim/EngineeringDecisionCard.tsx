"use client";

/**
 * components/sim/EngineeringDecisionCard.tsx
 *
 * Implements the Canonical 5-Question Engineering Decision Engine:
 * 1. What changed? (Parameter deltas against baseline)
 * 2. Why? (Physical causal mechanism: omega_n, zeta_s)
 * 3. Is it better? (ISO 2631-1 RMS, tire load variance, bump clearance, verdict)
 * 4. Can I trust it? (Rule 12 Provenance: model version, solver, backend, dataset, param version, build)
 * 5. What should I do? (Actionable prescriptive engineering recommendation)
 */

import React, { useState } from "react";
import {
  HelpCircle,
  TrendingUp,
  TrendingDown,
  ShieldCheck,
  CheckCircle2,
  AlertTriangle,
  ArrowRight,
  Sliders,
  Cpu,
  Zap,
  Info,
  ChevronDown,
} from "lucide-react";
import type { QCarParams } from "../../lib/qcarParams";
import { resolveValidityTier, type ValidityReport } from "../ModelValidity";
import { gateValidatedTier } from "../../lib/v2/status";
import {
  ISO_UNCOMFORTABLE_LIMIT,
  decisionTexts,
  type DecisionFacts,
} from "../../lib/decisionWording";

export interface EngineeringDecisionCardProps {
  currentParams: QCarParams;
  baselineParams?: QCarParams | null;
  results: any;
  validity?: ValidityReport | null;
}

export default function EngineeringDecisionCard({
  currentParams,
  baselineParams,
  results,
  validity,
}: EngineeringDecisionCardProps) {
  const [showProvenance, setShowProvenance] = useState(false);
  const [isCollapsed, setIsCollapsed] = useState(false);

  if (!results || results.error) return null;

  // 1. WHAT CHANGED?
  const paramDeltas: Array<{ label: string; current: number; base: number; delta: number; unit: string }> = [];
  if (baselineParams) {
    if (baselineParams.k_s !== currentParams.k_s) {
      paramDeltas.push({ label: "Spring Rate (k_s)", current: currentParams.k_s, base: baselineParams.k_s, delta: currentParams.k_s - baselineParams.k_s, unit: "N/m" });
    }
    if (baselineParams.c !== currentParams.c) {
      paramDeltas.push({ label: "Damping Rate (c)", current: currentParams.c, base: baselineParams.c, delta: currentParams.c - baselineParams.c, unit: "Ns/m" });
    }
    if (baselineParams.m_s !== currentParams.m_s) {
      paramDeltas.push({ label: "Sprung Mass (m_s)", current: currentParams.m_s, base: baselineParams.m_s, delta: currentParams.m_s - baselineParams.m_s, unit: "kg" });
    }
    if (baselineParams.k_t !== currentParams.k_t) {
      paramDeltas.push({ label: "Tire Stiffness (k_t)", current: currentParams.k_t, base: baselineParams.k_t, delta: currentParams.k_t - baselineParams.k_t, unit: "N/m" });
    }
  }

  // 2. WHY? (PHYSICAL CAUSAL MECHANISM) — synced with Motion Ratio MR and live solver outputs
  const mr = currentParams.MR ?? 1.0;
  const k_wheel = currentParams.k_s * mr * mr;
  const c_wheel = currentParams.c * mr * mr;
  const omega_n = Math.sqrt(k_wheel / Math.max(1, currentParams.m_s));
  const f_n_analytical = omega_n / (2 * Math.PI);
  const f_n = results.f_n_s ?? results.kpis?.fn_hz ?? f_n_analytical;
  const c_crit = 2 * Math.sqrt(k_wheel * Math.max(1, currentParams.m_s));
  const zeta_analytical = c_wheel / Math.max(1e-6, c_crit);
  const zeta = results.zeta_s ?? results.kpis?.zeta ?? zeta_analytical;

  // 3. IS IT BETTER?
  const accelRms =
    results.rms_body_accel_wk ??
    results.rms_body_accel ??
    results.kpis?.accel_rms ??
    (results.ddz_s ? Math.sqrt(results.ddz_s.reduce((acc: number, v: number) => acc + v * v, 0) / results.ddz_s.length) : null);
  const travelMaxMm =
    results.peak_susp_travel != null
      ? Number(results.peak_susp_travel) * 1000
      : (results.kpis?.travel_max_mm ?? (results.susp_travel ? Math.max(...results.susp_travel.map(Math.abs)) * 1000 : null));
  const tireRms = results.rms_tire_load ?? results.kpis?.tire_load_rms ?? (results.tire_defl ? Math.sqrt(results.tire_defl.reduce((acc: number, v: number) => acc + v * v, 0) / results.tire_defl.length) * 1000 : null);

  // No validity report means nothing has been checked. A VALIDATED tier also needs measured data
  // behind it, and this card has none, so it is gated before it can reach the verdict line.
  const validityTier = gateValidatedTier(validity ? resolveValidityTier(validity) : "UNVALIDATED", false) ?? "UNVALIDATED";
  const isOutOfDomain = validityTier === "OUT-OF-DOMAIN";

  const facts: DecisionFacts = {
    accelRms,
    accelIsIsoWeighted: results.rms_body_accel_wk != null,
    travelMaxMm,
    zeta,
    zetaFromSolver: results.zeta_s != null || results.kpis?.zeta != null,
    fNHz: f_n,
    fNFromSolver: results.f_n_s != null || results.kpis?.fn_hz != null,
    damperRateNPerM: currentParams.c,
    criticalDampingNPerM: c_crit,
    motionRatio: mr,
    validityTier,
    validityScore: validity?.score ?? null,
    roadProfile: currentParams.road_profile,
    modelLabel: results.backend || "QuarterCar 2-DOF Lumped Parameter Core",
    modelVersion: results.provenance?.model_version ?? null,
    solverLabel: results.solver ?? results.provenance?.solver ?? results.observability?.solver ?? null,
    buildLabel: results.build?.git_commit ?? results.solver_version ?? null,
    runId: results.run_id ?? null,
  };
  const texts = decisionTexts(facts);
  const verdict = isOutOfDomain ? "OUT-OF-DOMAIN" : texts.verdictLabel;
  const verdictColor =
    isOutOfDomain || (accelRms !== null && accelRms >= ISO_UNCOMFORTABLE_LIMIT)
      ? "text-rose-400 border-rose-500/40 bg-black/30"
      : accelRms === null
        ? "text-signal border-signal/40 bg-signal/10"
        : "text-signal border-signal/40 bg-black/30";
  const verdictDesc = texts.verdictDesc;
  const physicalMechanism = texts.mechanism;
  const recommendation = texts.recommendation;
  const prov = texts.provenance;

  // 4. CAN I TRUST IT? (RULE 12 PROVENANCE)

  // 5. WHAT SHOULD I DO?
  const hasActionableWarning =
    isOutOfDomain ||
    zeta < 0.25 ||
    zeta > 0.65 ||
    f_n > 1.8 ||
    (travelMaxMm != null && travelMaxMm > 70) ||
    (accelRms !== null && accelRms >= 0.63);

  return (
    <div
      role="region"
      aria-label="Engineering Decision Matrix"
      className="p-4 rounded-2xl bg-[#0e0e12] border border-[#26262e] text-white shadow-xl space-y-3 my-3"
    >
      {/* Header */}
      <div className="flex items-center justify-between border-b border-white/[0.06] pb-2.5">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-lg bg-signal/15 border border-signal/30 flex items-center justify-center">
            <Zap size={15} className="text-signal" />
          </div>
          <div>
            <h3 className="font-extrabold text-xs text-white uppercase tracking-wider">
              Engineering Decision Engine
            </h3>
            <p className="text-xs text-gray-400">
              What this model computed, why, and what it does not prove
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <span className={`px-2.5 py-0.5 rounded-full text-xs font-mono font-bold border ${verdictColor}`}>
            {verdict}
          </span>
          <button
            type="button"
            onClick={() => setIsCollapsed(!isCollapsed)}
            className="text-xs font-semibold text-zinc-400 hover:text-white px-2 py-0.5 rounded bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.08] flex items-center gap-1 transition-colors cursor-pointer"
            aria-label={isCollapsed ? "Expand Engineering Decision Matrix" : "Collapse Engineering Decision Matrix"}
          >
            <span>{isCollapsed ? "Expand" : "Collapse"}</span>
            <ChevronDown size={11} className={`transition-transform duration-200 ${isCollapsed ? "-rotate-90" : ""}`} />
          </button>
        </div>
      </div>

      {isCollapsed ? (
        <div className="flex items-center justify-between gap-3 px-3.5 py-2 rounded-xl bg-black/30 border border-signal/30 text-xs">
          <span className="text-signal font-semibold text-xs truncate flex-1">{recommendation}</span>
          <div className="flex items-center gap-2 text-xs font-mono text-zinc-400 shrink-0">
            {accelRms !== null && <span>ISO RMS: <strong className="text-white">{accelRms.toFixed(3)}</strong> m/s²</span>}
            {travelMaxMm !== null && <span>| Travel: <strong className="text-white">{travelMaxMm.toFixed(1)}</strong> mm</span>}
          </div>
        </div>
      ) : (
        /* 5-Question Grid */
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5 text-xs">
          {/* Q1: What changed? */}
          <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.05] space-y-1.5">
            <span className="text-xs uppercase font-bold text-gray-400 flex items-center gap-1">
              <Sliders size={12} className="text-signal" /> 1. What Changed?
            </span>
            {paramDeltas.length > 0 ? (
              <div className="space-y-1 text-xs font-mono">
                {paramDeltas.map((d) => (
                  <div key={d.label} className="flex justify-between items-center text-gray-300">
                    <span>{d.label}:</span>
                    <span className={d.delta > 0 ? "text-zinc-100" : "text-signal"}>
                      {d.delta > 0 ? `+${d.delta}` : d.delta} {d.unit}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-gray-400 text-xs">
                Nominal benchmark baseline setup active. No parameter delta recorded.
              </p>
            )}
          </div>

          {/* Q2: Why? */}
          <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.05] space-y-1.5">
            <span className="text-xs uppercase font-bold text-gray-400 flex items-center gap-1">
              <HelpCircle size={12} className="text-signal" /> 2. Why? (Physics Mechanism)
            </span>
            <p className="text-gray-300 text-xs leading-relaxed">
              {physicalMechanism}
            </p>
          </div>

          {/* Q3: Is it better? */}
          <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.05] space-y-1.5">
            <span className="text-xs uppercase font-bold text-gray-400 flex items-center gap-1">
              <TrendingUp size={12} className="text-signal" /> 3. Is It Better?
            </span>
            <p className="text-gray-200 text-xs leading-relaxed font-semibold">
              {verdictDesc}
            </p>
            <div className="flex gap-2 text-xs font-mono text-gray-400 pt-1">
              {accelRms !== null && <span>ISO RMS: <strong className="text-white">{accelRms.toFixed(3)}</strong> m/s²</span>}
              {travelMaxMm !== null && <span>| Travel: <strong className="text-white">{travelMaxMm.toFixed(1)}</strong> mm</span>}
            </div>
          </div>

          {/* Q4: Can I trust it? (Rule 12) */}
          <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.05] space-y-1.5 md:col-span-2 lg:col-span-1">
            <div className="flex items-center justify-between">
              <span className="text-xs uppercase font-bold text-gray-400 flex items-center gap-1">
                <ShieldCheck size={12} className="text-blue-400" /> 4. Can I Trust It?
              </span>
              <button
                type="button"
                onClick={() => setShowProvenance(!showProvenance)}
                className="text-xs text-blue-400 hover:underline flex items-center gap-0.5"
              >
                Rule 12 Provenance
                <ChevronDown size={11} className={`transition-transform ${showProvenance ? "rotate-180" : ""}`} />
              </button>
            </div>
            <p className={
              isOutOfDomain
                ? "text-rose-300 text-xs"
                : validityTier === "VALIDATED"
                  ? "text-signal text-xs"
                  : "text-zinc-100 text-xs"
            }>
              {texts.trustLine}
            </p>
            {showProvenance && (
              <div className="mt-2 p-2 rounded bg-black/50 border border-white/[0.06] text-xs font-mono space-y-0.5 text-gray-400">
                <div>Model: <span className="text-gray-200">{prov.model}</span></div>
                <div>Solver: <span className="text-gray-200">{prov.solver}</span></div>
                <div>Build: <span className="text-gray-200">{prov.build}</span></div>
                <div>Run: <span className="text-gray-200">{prov.run}</span></div>
                <div>Road Profile: <span className="text-gray-200">{prov.roadProfile}</span></div>
              </div>
            )}
          </div>

          {/* Q5: What should I do? */}
          <div className={`p-3 rounded-xl space-y-1.5 md:col-span-2 lg:col-span-2 ${
            hasActionableWarning
              ? "bg-black/30 border border-signal/30"
              : "bg-black/30 border border-signal/30"
          }`}>
            <span className={`text-xs uppercase font-bold flex items-center gap-1 ${
              hasActionableWarning ? "text-signal" : "text-signal"
            }`}>
              {hasActionableWarning ? <AlertTriangle size={12} /> : <CheckCircle2 size={12} />} 5. What Should I Do? (Actionable Recommendation)
            </span>
            <p className={`${hasActionableWarning ? "text-zinc-100" : "text-signal"} text-xs leading-relaxed font-semibold`}>
              {recommendation}
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
