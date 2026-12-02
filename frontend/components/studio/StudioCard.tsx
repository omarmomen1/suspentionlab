"use client";

import { ReactNode } from "react";

export interface StudioCardProps {
  title?: string;
  /** Right side of the header row: a badge, a link, a small action. */
  aside?: ReactNode;
  children: ReactNode;
  className?: string;
  testId?: string;
  bodyClassName?: string;
}

/**
 * The one card chrome every studio column uses: 1px hairline, panel fill, uppercase label.
 * Cards are the mock's unit of composition, so they are a primitive rather than per-page markup.
 */
export default function StudioCard({ title, aside, children, className = "", testId, bodyClassName = "p-3" }: StudioCardProps) {
  return (
    <section data-testid={testId} className={`rounded border border-hairline bg-panel ${className}`}>
      {title ? (
        <header className="flex items-center justify-between gap-2 border-b border-hairline px-3 py-2">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-400">{title}</h2>
          {aside}
        </header>
      ) : null}
      <div className={bodyClassName}>{children}</div>
    </section>
  );
}
