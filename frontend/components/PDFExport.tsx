"use client";
import { useState, useCallback } from "react";
import { FileDown, Loader2 } from "lucide-react";
import PlanGate from "./PlanGate";
import type { ReportDocument } from "../lib/report/model";
import { legacyReport } from "../lib/report/legacy";
import { saveReport } from "../lib/report/render";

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
  /** When set, the export is disabled and this sentence explains why (e.g. no run yet). */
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
  disabledReason,
}: PDFExportProps) {
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const handleExport = useCallback(async () => {
    setExporting(true);
    setExportError(null);
    try {
      // SL-07: a stored run is exported by the backend so the PDF carries the
      // authentic hashes and approval state instead of a browser-side render.
      if (runLabel) {
        const { downloadDecisionReport } = await import("../lib/reportExport");
        await downloadDecisionReport(runLabel);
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

      await saveReport(document, `${fileName}-${document.docId}.pdf`);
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
        disabled={exporting || Boolean(disabledReason)}
        title={disabledReason}
        className="flex items-center gap-1.5 px-3 py-1.5 bg-[#141416] border border-[#252525]
          hover:bg-[#1e1e20] rounded-lg text-xs font-medium transition-colors text-white disabled:opacity-40 shadow-sm"
      >
        {exporting
          ? <><Loader2 size={13} className="animate-spin text-signal" /> Generating PDF report…</>
          : <><FileDown size={13} className="text-signal" /> Export PDF Report</>}
      </button>
      {disabledReason && !exportError && (
        <span className="text-xs text-zinc-500">{disabledReason}</span>
      )}
      {exportError && (
        <span role="alert" className="text-xs text-rose-400 font-mono max-w-[240px] truncate" title={exportError}>
          Export failed: {exportError}
        </span>
      )}
    </PlanGate>
  );
}
