import React from "react";
import { correlationTuningView } from "../../lib/correlationTuning";

export default function SuggestedTuningCard({ data }: { data: any }) {
  const tuning = correlationTuningView(data);
  return (
    <div className="bg-neutral-950 border border-neutral-800 rounded-lg p-3">
      <div className="text-xs uppercase text-neutral-400">Suggested Tuning</div>
      <div data-testid="correlation-suggested-tuning" className="text-xs font-bold text-signal mt-1 space-y-1">
        {tuning.discrepancy && (
          <div data-testid="correlation-dominant-discrepancy" className="font-normal text-neutral-300">{tuning.discrepancy}</div>
        )}
        <div>{tuning.assessed ? tuning.params.join(", ") : "Not assessed"}</div>
      </div>
    </div>
  );
}
