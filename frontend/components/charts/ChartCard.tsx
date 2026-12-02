"use client";

import type { ReactNode } from "react";
import { TriangleAlert } from "lucide-react";

/** Frame for a chart: says whose data it is, so sample numbers can never pass as real. */
export default function ChartCard({
  title, caption, dataLabel, sample, children,
}: { title: string; caption?: string; dataLabel: string; sample: boolean; children: ReactNode }) {
  return (
    <figure className="rounded-xl border border-white/10 bg-white/[0.02] p-3 space-y-2" aria-label={title}>
      <figcaption className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-bold text-white">{title}</span>
        <span
          className={
            "inline-flex items-center gap-1 text-xs font-bold tracking-wider px-2 py-0.5 rounded border " +
            (sample ? "border-white/30 bg-carbon text-gray-100" : "border-signal/50 text-signal")
          }
        >
          {sample ? <><TriangleAlert size={12} aria-hidden="true" />SAMPLE DATA, NOT A CAR</> : "YOUR DATA"}
        </span>
        <span className="text-xs text-zinc-500">{dataLabel}</span>
      </figcaption>
      {children}
      {caption && <p className="text-xs text-zinc-500">{caption}</p>}
    </figure>
  );
}
