"use client";

import { Pin, PinOff } from "lucide-react";
import { StudioItem, isPinned } from "./viewMode";

export interface PanelChipsProps {
  /** Panels that exist on the page but are not currently in the grid. */
  panels: StudioItem[];
  pinned: readonly string[];
  onShow: (id: string) => void;
  onPin: (id: string) => void;
}

/**
 * The row under the grid. It exists so a compact page never looks like a page with
 * fewer charts than it has: every hidden panel is named here and one click brings it in.
 */
export default function PanelChips({ panels, pinned, onShow, onPin }: PanelChipsProps) {
  if (panels.length === 0) return null;
  return (
    <div data-testid="panel-chips" className="flex flex-wrap items-center gap-2 border-t border-white/10 pt-2">
      <span className="text-[10px] uppercase tracking-wide text-zinc-500">Also on this page</span>
      {panels.map((panel) => (
        <span key={panel.id} className="inline-flex items-center gap-1 border border-white/10 bg-[#13181D]">
          <button
            type="button"
            data-testid={`panel-chip-${panel.id}`}
            onClick={() => onShow(panel.id)}
            className="px-2 py-1 text-xs text-zinc-300 hover:text-zinc-50"
          >
            {panel.label}
          </button>
          <button
            type="button"
            aria-label={`${isPinned(pinned, panel.id) ? "Unpin" : "Pin"} ${panel.label}`}
            onClick={() => onPin(panel.id)}
            className="px-1 py-1 text-zinc-500 hover:text-[#C8F04B]"
          >
            {isPinned(pinned, panel.id) ? <PinOff size={12} /> : <Pin size={12} />}
          </button>
        </span>
      ))}
    </div>
  );
}
