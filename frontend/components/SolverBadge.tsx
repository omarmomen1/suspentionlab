"use client";

/**
 * SL-20: the solver label has one source of truth.
 *
 * `/quarter-car` printed "BDF Stiff ODE" while the registry runs RK45 with a
 * BDF fallback, and the loading stage on the same screen said "ADAPTIVE RK45".
 * This badge reads GET /api/v1/solvers (served from physics.solver_contract)
 * so the screen and /docs cannot disagree.
 */
import { useEffect, useState } from "react";
import { apiJson } from "../lib/api";

export interface SolverContract {
  primary_solver: string;
  fallback_solver?: string | null;
  stiffness_regime?: string;
  label: string;
}

export const SOLVER_LABEL_FALLBACK = "RK45 (BDF fallback)";

export default function SolverBadge({
  model = "quarter_car",
  prefix,
}: {
  model?: string;
  prefix?: string;
}) {
  const [contract, setContract] = useState<SolverContract | null>(null);

  useEffect(() => {
    let cancelled = false;
    apiJson<Record<string, SolverContract>>("/api/v1/solvers")
      .then((all) => {
        if (!cancelled) setContract(all?.[model] ?? null);
      })
      .catch(() => {
        if (!cancelled) setContract(null);
      });
    return () => {
      cancelled = true;
    };
  }, [model]);

  const label = contract?.label ?? SOLVER_LABEL_FALLBACK;
  return <span title={`Solver registry: ${model}`}>{prefix ? `${prefix}${label}` : label}</span>;
}
