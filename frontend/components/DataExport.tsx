"use client";
import { useState, useCallback } from "react";
import { Loader2, FileCode2 } from "lucide-react";
import PlanGate from "./PlanGate";
import { genericMatlabScript } from "../lib/export/matlab";

interface DataExportProps {
  results: Record<string, unknown> | null;
  fileName?: string;
  className?: string;
  /**
   * Refuse the export while it is true. A page that has a solve in flight
   * passes this, so the button cannot hand over the previous run's numbers.
   */
  disabled?: boolean;
  /** Why the export is refused; shown on the button and as the alert when it is reached anyway. */
  disabledReason?: string;
  /**
   * Build the whole script for a payload the flat writer cannot shape, such as
   * /handling's list of diagram points. When present it replaces `results`.
   */
  buildScript?: () => string;
  /** One line naming the model the file came from. Only quarter-car bags get a default note. */
  modelNote?: string;
}

export default function DataExport({
  results,
  fileName = "suspensionlab_export",
  className = "",
  disabled = false,
  disabledReason,
  buildScript,
  modelNote,
}: DataExportProps) {
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const handleExport = useCallback(() => {
    // The button is disabled while a solve is in flight. This guard covers the
    // other ways in, so a half-finished solve can never export the last run.
    if (disabled) {
      setExportError(disabledReason ?? "The export is not available while a solve is in flight.");
      return;
    }
    if (!results && !buildScript) return;
    setExporting(true);
    setExportError(null);
    
    try {
      // A page that knows its payload builds its own script. Everything else
      // hands over a bag of channels for the flat writer.
      let mScript: string;
      if (buildScript) {
        mScript = buildScript();
      } else {
        mScript = genericMatlabScript(results ?? {}, { fileName, modelNote });
      }

      // Trigger download
      const blob = new Blob([mScript], { type: "text/plain;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${fileName}.m`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error("Export failed:", err);
      setExportError("Failed to generate MATLAB script.");
    } finally {
      setExporting(false);
    }
  }, [results, fileName, disabled, disabledReason, buildScript, modelNote]);

  return (
    <PlanGate required="PRO" compact feature="Export MATLAB">
      <div className="inline-flex flex-col items-start gap-1">
        <button
          onClick={handleExport}
          disabled={exporting || disabled || !results}
          aria-disabled={exporting || disabled || !results}
          title={disabled ? disabledReason : undefined}
          className={`flex items-center gap-1.5 px-3 py-1.5 bg-[#141416] border border-[#252525]
            hover:bg-[#1e1e20] rounded-lg text-xs font-medium transition-colors disabled:opacity-40 ${className}`}>
          {exporting
            ? <><Loader2 size={13} className="animate-spin" /> Generating .m…</>
            : <><FileCode2 size={13} /> Export MATLAB</>}
        </button>
        {exportError && (
          <span className="text-xs text-rose-400 font-mono">{exportError}</span>
        )}
      </div>
    </PlanGate>
  );
}
