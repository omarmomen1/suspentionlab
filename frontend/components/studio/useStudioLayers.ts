"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ViewMode,
  loadPinned,
  loadViewMode,
  savePinned,
  saveViewMode,
  togglePin,
} from "./viewMode";

function browserStore(): Storage | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

/**
 * View mode and pinned ids for one studio page. Both survive a reload; neither
 * changes any solver state, so switching mode never costs a run.
 */
export function useStudioLayers(pageId: string) {
  const [mode, setModeState] = useState<ViewMode>("compact");
  const [pinned, setPinned] = useState<string[]>([]);

  useEffect(() => {
    const store = browserStore();
    setModeState(loadViewMode(store));
    setPinned(loadPinned(store, pageId));
  }, [pageId]);

  const setMode = useCallback(
    (next: ViewMode) => {
      setModeState(next);
      saveViewMode(browserStore(), next);
    },
    [],
  );

  const pin = useCallback(
    (id: string) => {
      setPinned((current) => {
        const next = togglePin(current, id);
        savePinned(browserStore(), pageId, next);
        return next;
      });
    },
    [pageId],
  );

  const unpin = useCallback(
    (id: string) => {
      setPinned((current) => {
        if (!current.includes(id)) return current;
        const next = current.filter((p) => p !== id);
        savePinned(browserStore(), pageId, next);
        return next;
      });
    },
    [pageId],
  );

  return useMemo(() => ({ mode, setMode, pinned, pin, unpin }), [mode, setMode, pinned, pin, unpin]);
}
