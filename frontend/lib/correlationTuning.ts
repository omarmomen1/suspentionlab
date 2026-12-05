/**
 * What the "Suggested Tuning" card may say. It only reports what the backend sent:
 * no invented default parameters, and an explicit not-assessed state when the backend
 * had nothing to compare (empty suggested params, null overall R2).
 */
export type TuningView = {
  assessed: boolean;
  discrepancy: string | null;
  params: string[];
};

type TuningInput = {
  dominant_discrepancy?: string | null;
  suggested_investigation_params?: unknown;
  correlation_health?: { overall_correlation_r2?: number | null; overall_r2?: number | null } | null;
} | null | undefined;

export function correlationTuningView(data: TuningInput): TuningView {
  const raw = data?.suggested_investigation_params;
  const params = Array.isArray(raw) ? raw.filter((p): p is string => typeof p === "string" && p.length > 0) : [];
  const d = typeof data?.dominant_discrepancy === "string" ? data.dominant_discrepancy.trim() : "";
  const discrepancy = d && d.toLowerCase() !== "none" ? d : null;
  return { assessed: params.length > 0, discrepancy, params };
}

export function overallR2Label(r2: number | null | undefined): string {
  return typeof r2 === "number" && Number.isFinite(r2) ? r2.toFixed(3) : "Not scored";
}
