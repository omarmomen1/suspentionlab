/**
 * SL-07: the "Export PDF Report" button must produce a file or a loud
 * error, never silence. When a run label exists the report is rendered by the
 * backend (authentic hashes, approval state, audit lineage); the client-side
 * jsPDF renderer stays as the fallback for screens with no stored run.
 *
 * This module fetches the report and returns its bytes. Handing them to the
 * person is deliverFile's job, so both export paths deliver a file the same way
 * and a refused download can be reported in one place.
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

export interface FetchedReport {
  blob: Blob;
  /** The name the file is saved under. */
  fileName: string;
}

/** Read what the server said, so the person is told the server's reason and not just a status. */
async function serverDetail(res: Response, fallback: string): Promise<string> {
  try {
    const body = await res.json();
    if (body?.detail) return String(body.detail);
    if (body?.message) return String(body.message);
  } catch {
    /* non-JSON body: keep the fallback */
  }
  return fallback;
}

export async function fetchDecisionReport(runLabel: string): Promise<FetchedReport> {
  const res = await apiFetch("/api/v1/reports/decision_report", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ run_label: runLabel, format: "pdf" }),
  });

  if (!res.ok) {
    throw new ReportExportError(
      await serverDetail(res, `Report export failed (HTTP ${res.status}).`),
      res.status,
    );
  }

  const contentType = (res.headers.get("content-type") || "").toLowerCase();
  const blob = await res.blob();
  if (!blob.size) {
    throw new ReportExportError("The server returned an empty report. Nothing was downloaded.", res.status);
  }
  // A 200 is not a PDF. Saving an error page under a .pdf name hands the person
  // a file that will not open, so refuse it and say what arrived instead.
  if (!contentType.includes("application/pdf")) {
    let excerpt = "";
    try {
      excerpt = (await blob.text()).replace(/\s+/g, " ").slice(0, 160);
    } catch {
      /* not text: the content type is the whole story */
    }
    throw new ReportExportError(
      `The server did not return a PDF (it sent ${contentType || "an unlabelled response"}).` +
        (excerpt ? ` It said: ${excerpt}` : ""),
      res.status,
    );
  }

  return { blob, fileName: `SuspensionLab-Decision-Report-${runLabel}.pdf` };
}
