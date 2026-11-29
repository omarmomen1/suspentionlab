/**
 * SL-08: single formatter for the /quarter-car completion toast.
 *
 * The toast and the KPI panel must read the same result object (`f_n_s`,
 * `zeta_s`). When a field is absent the toast names it instead of inventing a
 * value, so the two surfaces can never disagree.
 */
export interface QuarterCarCompletionToast {
  message: string;
  type: "success" | "error" | "info";
}

export function formatQuarterCarCompletionToast(
  result: Record<string, unknown> | null | undefined
): QuarterCarCompletionToast {
  const rawFreq = result?.f_n_s;
  const rawZeta = result?.zeta_s;
  const freq = typeof rawFreq === "number" && Number.isFinite(rawFreq) ? rawFreq : null;
  const zeta = typeof rawZeta === "number" && Number.isFinite(rawZeta) ? rawZeta : null;

  if (freq !== null && zeta !== null) {
    return {
      message: `Solved — ride frequency ${freq.toFixed(2)} Hz, damping ratio ${zeta.toFixed(3)}`,
      type: "success",
    };
  }

  const missing = [
    freq === null ? "f_n_s (ride frequency)" : null,
    zeta === null ? "zeta_s (damping ratio)" : null,
  ]
    .filter(Boolean)
    .join(" and ");

  return {
    message: `Solved — ${missing} absent from the solver result, so the ride frequency and damping ratio cannot be reported.`,
    type: "info",
  };
}
