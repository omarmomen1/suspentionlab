export type ReportLoadErrorKind = "signed_out" | "plan" | "other";

/** Classify an apiJson error ("API 401 ...") so the page can show a plain state instead of raw API JSON. */
export function classifyReportLoadError(message: string | null | undefined): ReportLoadErrorKind {
  const m = /^API (\d{3})\b/.exec(message || "");
  if (!m) return "other";
  if (m[1] === "401") return "signed_out";
  if (m[1] === "403") return "plan";
  return "other";
}
