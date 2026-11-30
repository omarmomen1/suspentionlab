/**
 * SL-07: the "Export 3-Page Vector PDF" button must produce a file or a loud
 * error, never silence. When a run label exists the report is rendered by the
 * backend (authentic hashes, approval state, audit lineage); the client-side
 * jsPDF renderer stays as the fallback for screens with no stored run.
 */
import { apiFetch } from "./api";

export class ReportExportError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ReportExportError";
    this.status = status;
  }
}

export async function downloadDecisionReport(runLabel: string): Promise<void> {
  const res = await apiFetch("/api/v1/reports/decision_report", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ run_label: runLabel, format: "pdf" }),
  });

  if (!res.ok) {
    let detail = `Report export failed (HTTP ${res.status}).`;
    try {
      const body = await res.json();
      if (body?.detail) detail = String(body.detail);
      else if (body?.message) detail = String(body.message);
    } catch {
      /* non-JSON error body: keep the status message */
    }
    throw new ReportExportError(detail, res.status);
  }

  const blob = await res.blob();
  if (!blob.size) {
    throw new ReportExportError("The server returned an empty PDF. Nothing was downloaded.", 200);
  }

  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  // The backend renders a real PDF for format "pdf". Name the file for what actually arrived, so a
  // document is never saved as ".pdf" with HTML inside.
  const isPdf = (res.headers.get("content-type") || blob.type || "").toLowerCase().includes("application/pdf");
  link.download = `SuspensionLab-Decision-Report-${runLabel}.${isPdf ? "pdf" : "html"}`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
