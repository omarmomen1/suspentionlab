"use client";

export interface StudioFooterProps {
  /** A labelled way into the page's own provenance list. Replaces an unlabelled count in the hero. */
  provenance?: { label: string; onClick: () => void } | null;
  build?: string | null;
  inputHash?: string | null;
  runAt?: string | null;
  acceptance?: string | null;
}

/**
 * The strip along the bottom of every studio page: which build produced this screen, which
 * inputs, when it ran, and what it claims. It is the page's own receipt.
 */
export default function StudioFooter({ provenance, build, inputHash, runAt, acceptance }: StudioFooterProps) {
  const items: Array<{ key: string; label: string; value: string; mono?: boolean }> = [];
  if (build) items.push({ key: "build", label: "build", value: build, mono: true });
  if (inputHash) items.push({ key: "hash", label: "input hash", value: inputHash, mono: true });
  if (runAt) items.push({ key: "run", label: "run", value: runAt, mono: true });
  items.push({ key: "acceptance", label: "acceptance claim", value: acceptance || "none" });
  return (
    <footer
      data-testid="studio-footer"
      className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-1 border-t border-hairline bg-black px-4 py-1.5 text-xs text-gray-500"
    >
      {provenance ? (
        <button
          type="button"
          data-testid="studio-footer-provenance"
          onClick={provenance.onClick}
          className="text-gray-300 underline decoration-dotted underline-offset-2 hover:text-signal"
        >
          {provenance.label}
        </button>
      ) : null}
      {items.map((item) => (
        <span key={item.key} className="inline-flex items-baseline gap-1">
          <span>{item.label}</span>
          <span className={`${item.mono ? "font-mono" : ""} text-gray-300`}>{item.value}</span>
        </span>
      ))}
    </footer>
  );
}
