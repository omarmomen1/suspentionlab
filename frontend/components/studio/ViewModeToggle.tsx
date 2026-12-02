"use client";

import { ViewMode } from "./viewMode";

export interface ViewModeToggleProps {
  mode: ViewMode;
  onChange: (mode: ViewMode) => void;
  className?: string;
}

const OPTIONS: { value: ViewMode; label: string; hint: string }[] = [
  { value: "compact", label: "Compact", hint: "The pinned panels and the four headline numbers" },
  { value: "full", label: "Full data", hint: "Every panel, every number, every input on one screen" },
];

/** The only control that changes how much of the page is on screen. */
export default function ViewModeToggle({ mode, onChange, className = "" }: ViewModeToggleProps) {
  return (
    <div
      role="group"
      aria-label="How much of this page is on screen"
      data-testid="view-mode-toggle"
      className={`inline-flex items-center gap-1 border border-white/10 bg-[#13181D] p-1 ${className}`}
    >
      {OPTIONS.map((option) => {
        const active = option.value === mode;
        return (
          <button
            key={option.value}
            type="button"
            title={option.hint}
            aria-pressed={active}
            data-testid={`view-mode-${option.value}`}
            onClick={() => onChange(option.value)}
            className={`px-3 py-1 text-xs font-medium transition-colors ${
              active ? "bg-[#C8F04B] text-[#0B0F12]" : "text-zinc-400 hover:text-zinc-100"
            }`}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}
