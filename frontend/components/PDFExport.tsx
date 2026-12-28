"use client";
import { useState, useCallback } from "react";
import { FileDown, Loader2 } from "lucide-react";
import PlanGate from "./PlanGate";
import type { ReportDocument } from "../lib/report/model";
import { legacyReport } from "../lib/report/legacy";
import { reportBlob } from "../lib/report/render";
import { deliverFile, type DeliveredFile } from "../lib/report/deliver";

export interface PinnedLedgerRow {
  parameter: string;
  /** Preformatted value; missing values arrive as "Not available". */
  value: string;
  unit: string;
  source: string;
}

interface ParamChange {
  parameter: string;
  baseline: string;
  simulated: string;
  delta: string;
}

interface PDFExportProps {
  /**
   * The document to export, built from the run. Preferred: a studio that knows
   * its payload builds its own model (lib/report/handling.ts, lap14.ts), so the
   * PDF is that run and nothing else.
   */
  buildReport?: () => ReportDocument;
  /** An already-built document. Ignored when buildReport is present. */
  report?: ReportDocument;
  /**
   * Refuse the export while it is true. A page that has a run in flight passes
   * this, so the button cannot produce a document from the previous run.
   */
  disabled?: boolean;
  /** Why the export is refused; shown on the button and as the alert when it is reached anyway. */
  disabledReason?: string;
  /** Stored run label; when present the PDF is rendered server-side (SL-07). */
  runLabel?: string;
  captureId?: string;
  fileName?: string;

  // Legacy props for the screens that hand over a bag of values instead of a
  // run model. They are printed as given; nothing is defaulted from them.
  title?: string;
  docId?: string;
  vehicleRef?: string;
  setupRef?: string;
  trackRef?: string;
  tireRef?: string;
  telemetryRef?: string;
  solverVersion?: string;
  physicsVersion?: string;
  softwareBuild?: string;
  inputHash?: string;
  resultHash?: string;
  artifactHash?: string;
  validationStatus?: string;
  correlationPct?: number;
  comfortCategory?: string;
  metrics?: Record<string, unknown>;
  /** Chart series the caller holds for its own run; drawn only when present. */
  plotData?: Record<string, unknown>;
  paramChanges?: ParamChange[];
  pinnedRows?: PinnedLedgerRow[];
  approval?: {
    status?: string;
    name?: string;
    role?: string;
    timestamp?: string;
    comment?: string;
    signature?: string;
  };
}

export default function PDFExport({
  buildReport,
  report,
  runLabel,
  disabled = false,
  disabledReason,
  fileName = "SuspensionLab-Engineering-Report",
  title,
  docId,
  vehicleRef,
  setupRef,
  trackRef,
  tireRef,
  telemetryRef,
  solverVersion,
  physicsVersion,
  softwareBuild,
  inputHash,
  resultHash,
  artifactHash,
  validationStatus,
  correlationPct,
  comfortCategory,
  metrics,
  plotData,
  paramChanges,
  pinnedRows,
  approval,
}: PDFExportProps) {
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);
  const [delivered, setDelivered] = useState<DeliveredFile | null>(null);

  const handleExport = useCallback(async () => {
    // The button is disabled while a run is in flight. This guard covers the
    // other ways in (keyboard, a programmatic click, a future caller), so a
    // half-finished run can never be exported as the run.
    if (disabled) {
      setExportError(disabledReason ?? "The export is not available while a run is in flight.");
      return;
    }
    setExporting(true);
    setExportError(null);
    setDelivered(null);
    try {
      // SL-07: a stored run is exported by the backend so the PDF carries the
      // authentic hashes and approval state instead of a browser-side render.
      if (runLabel) {
        const { fetchDecisionReport } = await import("../lib/reportExport");
        const fetched = await fetchDecisionReport(runLabel);
        setDelivered(await deliverFile(fetched.blob, fetched.fileName));
        return;
      }

      const document = buildReport
        ? buildReport()
        : report ??
          legacyReport({
            title: title ?? "Engineering report",
            docId,
            vehicleRef,
            setupRef,
            trackRef,
            tireRef,
            telemetryRef,
            solverVersion,
            physicsVersion,
            softwareBuild,
            inputHash,
            resultHash,
            artifactHash,
            validationStatus,
            correlationPct,
            comfortCategory,
            metrics,
            plotData: plotData as Parameters<typeof legacyReport>[0]["plotData"],
            paramChanges,
            pinnedRows,
            approval,
          });

      const blob = await reportBlob(document);
      setDelivered(await deliverFile(blob, `${fileName}-${document.docId}.pdf`));
    } catch (err) {
      console.error("PDF export failed:", err);
      setExportError(err instanceof Error ? err.message : String(err));
    } finally {
      setExporting(false);
    }
  }, [
    buildReport,
    report,
    runLabel,
    disabled,
    disabledReason,
    fileName,
    title,
    docId,
    vehicleRef,
    setupRef,
    trackRef,
    tireRef,
    telemetryRef,
    solverVersion,
    physicsVersion,
    softwareBuild,
    inputHash,
    resultHash,
    artifactHash,
    validationStatus,
    correlationPct,
    comfortCategory,
    metrics,
    plotData,
    paramChanges,
    pinnedRows,
    approval,
  ]);

  return (
    <PlanGate required="PRO" compact feature="Export PDF">
      <button
        onClick={handleExport}
        disabled={exporting || disabled}
        aria-disabled={exporting || disabled}
        title={disabled ? disabledReason : undefined}
        className="flex items-center gap-1.5 px-3 py-1.5 bg-[#141416] border border-[#252525]
          hover:bg-[#1e1e20] rounded-lg text-xs font-medium transition-colors text-white disabled:opacity-40 shadow-sm"
      >
        {exporting
          ? <><Loader2 size={13} className="animate-spin text-signal" /> Generating PDF report…</>
          : <><FileDown size={13} className="text-signal" /> Export PDF Report</>}
      </button>
      {exportError && (
        <span
          role="alert"
          aria-live="assertive"
          className="text-xs text-rose-400 font-mono max-w-[320px] whitespace-normal leading-snug"
        >
          Export failed: {exportError}
        </span>
      )}
      {delivered && (
        // The download may have been suppressed without an error. The link is the guarantee:
        // the file is here whether or not the browser saved it.
        <span role="status" aria-live="polite" className="text-xs text-slate-300 font-mono max-w-[320px] whitespace-normal leading-snug">
          Report ready:{" "}
          <a
            href={delivered.url}
            download={delivered.fileName}
            target="_blank"
            rel="noopener"
            className="text-signal underline hover:text-signal/80"
          >
            {delivered.fileName}
          </a>
          . If no download started, open the link.
        </span>
      )}
    </PlanGate>
  );
}
