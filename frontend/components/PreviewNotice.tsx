"use client";

import { useEffect, useState } from "react";

// Preview build notice. One line, part of the page chrome, no layout shift: it is a
// shrink-0 strip between the scrolling main area and the footer.
//
// Dismissal is session-scoped on purpose. sessionStorage dies with the tab, so the next
// visitor (and the next browser session) sees the notice again; nothing is stored on the
// server and no cookie is set. Hiding it only affects the person who dismissed it.
const STORAGE_KEY = "sl-preview-notice-dismissed";

export default function PreviewNotice() {
  const [hidden, setHidden] = useState(false);

  useEffect(() => {
    try {
      if (window.sessionStorage.getItem(STORAGE_KEY) === "1") setHidden(true);
    } catch {
      /* storage blocked: keep the notice visible */
    }
  }, []);

  if (hidden) return null;

  return (
    <div
      role="note"
      aria-label="Preview build notice"
      className="shrink-0 flex items-center gap-3 border-t border-[rgba(255,255,255,0.10)] bg-[#0C0F12] px-6 py-1.5 text-xs leading-[1.4] text-zinc-400"
    >
      {/* Wrapped, not truncated: the sentence names the one thing a first-time visitor has to know
          before a solve feels broken, and at 390 px a single line cut it at "running ...". */}
      <p className="min-w-0 flex-1">
        <span
          aria-hidden
          className="mr-2 inline-block h-1.5 w-1.5 rounded-full bg-[#C8F04B] align-middle"
        />
        <span className="font-medium text-[#C8F04B]">Preview build.</span>{" "}
        Under active development, running on free hosting, so solves can be slow.
      </p>
      <button
        type="button"
        onClick={() => {
          try {
            window.sessionStorage.setItem(STORAGE_KEY, "1");
          } catch {
            /* storage blocked: dismissal simply does not persist */
          }
          setHidden(true);
        }}
        aria-label="Dismiss preview notice for this session"
        className="shrink-0 rounded px-1 text-zinc-500 transition-colors hover:text-zinc-200 focus:outline-none focus-visible:ring-1 focus-visible:ring-[#C8F04B]"
      >
        ×
      </button>
    </div>
  );
}
