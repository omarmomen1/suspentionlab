"use client";

import type { ReactNode } from "react";

/**
 * The page behind the "Session expired" modal, while that modal is open.
 *
 * On production a visitor whose session had expired saw the modal over the ordinary sign-in card.
 * Both looked usable; the modal's fields worked and the card's did nothing, because the overlay
 * swallowed every click. Someone reaching for the Sign In button they recognised got silence, and
 * concluded the product was broken.
 *
 * So the subtree is hidden rather than disabled. A greyed-out second form is still a second form
 * asking the reader to choose between two identical things; a hidden one is not a choice at all.
 * Three separate mechanisms, because each covers a case the others do not:
 *   - `visibility: hidden` takes it out of the accessibility tree and off the hit test, and it
 *     inherits, so every descendant goes with it;
 *   - `inert` stops focus and clicks reaching anything inside, including through a keyboard;
 *   - `aria-hidden` states the same thing to assistive technology that does not implement `inert`.
 *
 * `display: contents` keeps the wrapper out of layout: the app shell's flex and grid parents see the
 * same children they saw before, so nothing moves when this is added.
 */
export default function ReAuthGate({
  hidden,
  // Optional, as React's own PropsWithChildren makes it: the gate is a wrapper, and wrapping nothing
  // is not an error. Declaring it required made `createElement(Gate, { hidden }, child)` fail to
  // typecheck, because createElement's props parameter is typed as the whole prop object.
  children,
}: {
  hidden: boolean;
  children?: ReactNode;
}) {
  return (
    <div
      data-testid="reauth-gated-content"
      data-hidden={hidden ? "true" : "false"}
      className="contents"
      inert={hidden || undefined}
      aria-hidden={hidden || undefined}
      style={hidden ? { visibility: "hidden" } : undefined}
    >
      {children}
    </div>
  );
}
