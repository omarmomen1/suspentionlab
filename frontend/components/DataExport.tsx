"use client";
import { useState, useCallback } from "react";
import { Loader2, FileCode2 } from "lucide-react";
import PlanGate from "./PlanGate";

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
}

export default function DataExport({
  results,
  fileName = "suspensionlab_export",
  className = "",
  disabled = false,
  disabledReason,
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
    if (!results) return;
    setExporting(true);
    setExportError(null);
    
    try {
      let mScript = `% SuspensionLab Simulation Export\n`;
      mScript += `% Generated on: ${new Date().toISOString()}\n`;
      mScript += `% Note: f_n_s / zeta_s / omega_n_s are coupled 4-state ODE eigenvalues (distinct from uncoupled sqrt(k_w/m_s) preview).\n\n`;
      
      const arrays: Record<string, number[]> = {};
      const scalars: Record<string, number | string> = {};

      // Parse results into arrays and scalars
      for (const [key, value] of Object.entries(results)) {
        if (Array.isArray(value) && value.length > 0 && typeof value[0] === "number") {
          arrays[key] = value as number[];
        } else if (typeof value === "number" || typeof value === "string") {
          scalars[key] = value;
        }
      }

      // Write scalars
      mScript += `% --- Parameters & KPIs ---\n`;
      for (const [key, value] of Object.entries(scalars)) {
        if (typeof value === "string") {
          mScript += `${key} = '${value.replace(/'/g, "''")}';\n`;
        } else {
          mScript += `${key} = ${value};\n`;
        }
      }
      mScript += `\n`;

      // Write arrays
      mScript += `% --- Time Series & Arrays ---\n`;
      for (const [key, value] of Object.entries(arrays)) {
        // Format array as MATLAB vector: [v1, v2, v3, ...]
        mScript += `${key} = [`;
        mScript += value.map(v => Number.isFinite(v) ? v.toString() : "NaN").join(", ");
        mScript += `];\n`;
      }
      mScript += `\n`;

      // Add basic plotting if time exists
      if (arrays["time"]) {
        mScript += `% --- Basic Visualization ---\n`;
        mScript += `figure('Name', 'SuspensionLab Results', 'Color', 'w');\n`;
        
        const yVars = ["z_s", "ddz_s", "susp_travel", "a_y", "yaw_rate"];
        const toPlot = yVars.filter(v => arrays[v]);
        
        if (toPlot.length > 0) {
          toPlot.forEach((v, idx) => {
            mScript += `subplot(${toPlot.length}, 1, ${idx + 1});\n`;
            mScript += `plot(time, ${v}, 'LineWidth', 1.5);\n`;
            mScript += `grid on;\n`;
            mScript += `ylabel('${v.replace(/_/g, "\\_")}');\n`;
            if (idx === toPlot.length - 1) mScript += `xlabel('Time (s)');\n`;
          });
        }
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
  }, [results, fileName, disabled, disabledReason]);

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
