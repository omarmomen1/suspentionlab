"use client";

import { ReactNode, useState } from "react";
import PanelChips from "../studio/PanelChips";
import { StudioItem, panelClassName, panelVisibility } from "../studio/viewMode";
import { useStudioLayers } from "../studio/useStudioLayers";

export type StudioLayersState = ReturnType<typeof useStudioLayers>;

export interface DeckPanel {
  item: StudioItem;
  body: ReactNode;
}

/**
 * Lane-local panel deck for the records and ops pages: every panel stays mounted, Compact
 * shows the pinned and active ones, and the in-card chips name all of them. Mirrors how the
 * ApexSim page drives PanelChips, without touching the shared studio components.
 */
export function usePanelDeck(layers: StudioLayersState, panels: StudioItem[], firstId?: string) {
  const [activeId, setActiveId] = useState<string>(firstId ?? panels[0]?.id ?? "");
  const visibility = panelVisibility(layers.mode, panels, layers.pinned, activeId);
  const show = (id: string) => {
    setActiveId(id);
    if (layers.mode === "full" && typeof document !== "undefined") {
      document.getElementById(`panel-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };
  return { activeId, visibility, show };
}

export default function PanelDeck({
  layers,
  deck,
  panels,
  caption,
}: {
  layers: StudioLayersState;
  deck: ReturnType<typeof usePanelDeck>;
  panels: DeckPanel[];
  caption?: string;
}) {
  return (
    <div className="rounded border border-hairline bg-panel" data-testid="panel-deck">
      <div className="space-y-3 p-2">
        {panels.map(({ item, body }) => (
          <section
            key={item.id}
            id={`panel-${item.id}`}
            data-testid={`panel-${item.id}`}
            data-panel-state={deck.visibility.shown.includes(item.id) ? "shown" : "hidden"}
            className={panelClassName(deck.visibility, item.id)}
          >
            {body}
          </section>
        ))}
      </div>
      <PanelChips
        panels={panels.map((p) => p.item)}
        activeId={deck.activeId}
        pinned={layers.pinned}
        onShow={deck.show}
        onPin={layers.pin}
        variant="in-card"
        caption={caption}
      />
    </div>
  );
}
