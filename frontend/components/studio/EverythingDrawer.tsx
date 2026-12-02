"use client";

import { createPortal } from "react-dom";
import { Pin, PinOff, X } from "lucide-react";
import { StudioItem, buildInventory, isPinned, isPinnable } from "./viewMode";

export interface EverythingDrawerProps {
  open: boolean;
  title?: string;
  items: StudioItem[];
  pinned: readonly string[];
  onClose: () => void;
  onPin: (id: string) => void;
}

/**
 * "Everything on this page". The same inventory the redesign checklist is built from,
 * inside the app: every number, panel, control and export, with the layer it lives in
 * and a pin button. It is the proof that nothing was removed to make Compact work.
 */
export default function EverythingDrawer({
  open,
  title = "Everything on this page",
  items,
  pinned,
  onClose,
  onPin,
}: EverythingDrawerProps) {
  if (!open) return null;
  const groups = buildInventory(items);
  const overlay = (
    <div className="fixed inset-0 z-[100] flex justify-end" role="dialog" aria-modal="true" aria-label={title}>
      <button type="button" aria-label="Close" onClick={onClose} className="flex-1 bg-black/60" />
      <aside
        data-testid="everything-drawer"
        className="h-full w-full max-w-md overflow-y-auto border-l border-white/10 bg-[#0B0F12] p-4 text-zinc-200"
      >
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-zinc-100">{title}</h2>
          <button type="button" onClick={onClose} aria-label="Close" className="text-zinc-500 hover:text-zinc-100">
            <X size={16} />
          </button>
        </div>
        <p className="mb-4 text-xs text-zinc-500">
          {items.length} items. Nothing here is hidden by Compact; this is the list of what exists and where it lives.
        </p>
        {groups.map((group) => (
          <section key={group.layer} className="mb-4">
            <h3 className="mb-1 text-xs uppercase tracking-wide text-zinc-500">
              {group.title} ({group.items.length})
            </h3>
            <ul className="divide-y divide-white/5 border border-white/10">
              {group.items.map((item) => (
                <li key={item.id} className="flex items-center justify-between gap-2 px-2 py-1.5">
                  <span className="text-xs text-zinc-300">
                    {item.label}
                    <span className="ml-2 text-xs uppercase tracking-wide text-zinc-600">{item.kind}</span>
                  </span>
                  {isPinnable(item.kind) ? (
                    <button
                      type="button"
                      aria-label={`${isPinned(pinned, item.id) ? "Unpin" : "Pin"} ${item.label}`}
                      onClick={() => onPin(item.id)}
                      className="text-zinc-500 hover:text-[#C8F04B]"
                    >
                      {isPinned(pinned, item.id) ? <PinOff size={12} /> : <Pin size={12} />}
                    </button>
                  ) : (
                    <span className="text-xs text-zinc-600">in place</span>
                  )}
                </li>
              ))}
            </ul>
          </section>
        ))}
      </aside>
    </div>
  );
  // Portalled to the body: the app's fixed nav bar is a sibling stacking context and
  // would otherwise paint over the drawer's own header.
  if (typeof document === "undefined") return overlay;
  return createPortal(overlay, document.body);
}
