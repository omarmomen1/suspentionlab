"use client";

export interface ParamInputProps {
  id: string;
  label: string;
  value: number;
  unit?: string;
  step?: number;
  min?: number;
  max?: number;
  onChange: (value: number) => void;
}

/** One numeric input in the mock's dark, hairline style. Label left, field and unit right. */
export default function ParamInput({ id, label, value, unit, step = 1, min, max, onChange }: ParamInputProps) {
  return (
    <div className="flex items-center justify-between gap-2">
      <label htmlFor={id} className="min-w-0 flex-1 text-xs leading-tight text-gray-400">
        {label}
      </label>
      <div className="relative shrink-0">
        <input
          id={id}
          type="number"
          step={step}
          min={min}
          max={max}
          value={Number.isFinite(value) ? value : ""}
          onChange={(e) => onChange(Number(e.target.value))}
          className={`w-28 rounded border border-hairline bg-carbon py-1.5 pl-2 text-right font-mono text-xs text-white focus:border-signal focus:outline-none ${
            unit ? "pr-10" : "pr-2"
          }`}
        />
        {unit ? (
          <span className="pointer-events-none absolute right-2 top-1/2 -translate-y-1/2 text-xs text-gray-500">{unit}</span>
        ) : null}
      </div>
    </div>
  );
}

export function ParamGroup({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="space-y-2">
      <h3 className="border-b border-hairline pb-1.5 text-xs font-semibold uppercase tracking-wide text-gray-400">{title}</h3>
      {children}
    </div>
  );
}
