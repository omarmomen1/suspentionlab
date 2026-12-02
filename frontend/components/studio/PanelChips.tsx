"use client";

import { Pin, PinOff } from "lucide-react";
import { StudioItem, isPinned } from "./viewMode";

export interface PanelChipsProps {
  /** Every panel the page has. In the in-card variant they are all listed, active one marked. */
  panels: StudioItem[];
  /** The panel currently on screen. */
  activeId?: string | null;
  pinned: readonly string[];
  onShow: (id: string) => void;
  onPin: (id: string) => void;
  /**
   * in-card: the mock's footer row inside the panel card, every panel named, current one dotted.
   * row: the older standalone row that lists only what is off screen.
   */
  variant?: "in-card" | "row";
  caption?: string;
}

/**
 * Panel navigation. The mock puts it inside the panel card so a reader can see the page has
 * more panels without leaving it: "click any panel to bring it into the cockpit".
 */
export default function PanelChips({
  panels,
  activeId,
  pinned,
  onShow,
  onPin,
  variant = "in-card",
  caption,
}: PanelChipsProps) {
  const inCard = variant === "in-card";
  const listed = inCard ? panels : panels.filter((p) => p.id !== activeId);
  if (listed.length === 0) return null;

  return (
    <div
      data-testid="panel-chips"
      data-variant={variant}
      className={
        inCard
          ? "border-t border-hairline px-2 py-2"
          : "flex flex-wrap items-center gap-2 border-t border-white/10 pt-2"
      }
    >
      <div className="flex flex-wrap items-center gap-1.5">
        {!inCard ? (
          <span className="text-xs uppercase tracking-wide text-gray-500">Also on this page</span>
        ) : null}
        {listed.map((panel) => {
          const active = panel.id === activeId;
          return (
            <span
              key={panel.id}
              className={`inline-flex items-center gap-1 rounded-full border ${
                active ? "border-signal/60 bg-signal/10" : "border-hairline bg-carbon"
              }`}
            >
              <button
                type="button"
                data-testid={`panel-chip-${panel.id}`}
                aria-current={active ? "true" : undefined}
                onClick={() => onShow(panel.id)}
                className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs ${
                  active ? "text-signal" : "text-gray-300 hover:text-white"
                }`}
              >
                {active ? <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-signal" /> : null}
                {panel.label}
              </button>
              <button
                type="button"
                aria-label={`${isPinned(pinned, panel.id) ? "Unpin" : "Pin"} ${panel.label}`}
                onClick={() => onPin(panel.id)}
                className="px-1 py-1 text-gray-500 hover:text-signal"
              >
                {isPinned(pinned, panel.id) ? <PinOff size={12} /> : <Pin size={12} />}
              </button>
            </span>
          );
        })}
      </div>
      {inCard ? (
        <p className="mt-1.5 text-xs text-gray-500">
          {caption ?? "Click any panel to bring it into the cockpit. Nothing leaves the page."}
        </p>
      ) : null}
    </div>
  );
}
