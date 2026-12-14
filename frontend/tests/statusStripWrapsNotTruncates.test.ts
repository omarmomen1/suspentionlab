import { describe, it, expect, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

(globalThis as any).React = React;

vi.mock("next/link", () => ({
  default: ({ href, children, prefetch: _prefetch, ...props }: any) =>
    React.createElement("a", { href, ...props }, children),
}));

import WorkspaceStatusBar from "../components/WorkspaceStatusBar";
import { WorkspaceProvider } from "../contexts/WorkspaceContext";
import { AuthContext } from "../contexts/AuthContext";

/** The three workspace values the strip exists to show. Two of them carry the words that matter
 *  most on that strip: "not measured" and "not a revision". */
const VALUES = [
  "GT3 class-typical baseline (not measured)",
  "Class-typical aero setup (not a revision)",
  "Circuit de Spa-Francorchamps",
];

function render() {
  const auth: any = {
    user: null,
    token: null,
    loading: false,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
    authHeader: () => ({}),
    fetchWithAuth: vi.fn(),
    can: () => false,
    refreshSession: vi.fn(),
  };
  return renderToStaticMarkup(
    React.createElement(
      AuthContext.Provider,
      { value: auth },
      React.createElement(WorkspaceProvider, null, React.createElement(WorkspaceStatusBar))
    )
  );
}

describe("the status strip shows its values whole", () => {
  it("renders each value in full, with no middle ellipsis anywhere", () => {
    const html = render();
    for (const value of VALUES) expect(html).toContain(value);
    // The title and aria-label carry the whole value either way, so the assertion that pins this is
    // the one below: a character-budget truncation leaves "…" in the visible text ("GT3 class-…
    // measured)"), which is what a reader saw at 390 and 320 before the strip wrapped.
    expect(html).not.toContain("…");
  });

  it("wraps below sm and stays one row from sm up", () => {
    const html = render();
    // Below sm the row wraps. That is the phone fix: three values in one row were clipped behind a
    // horizontal scroll nothing announced, and a clip costs the reader the value.
    expect(html).toContain("flex-wrap");
    // From sm up there is room, and wrapping there cost every page a second band across the top:
    // 74 px in two rows at 1440 where the strip is 34 px in one.
    expect(html).toContain("sm:flex-nowrap");
    expect(html).toContain("sm:whitespace-nowrap");
    // A bare horizontal scroll on the phone row is the defect this file exists for. The sm-prefixed
    // one is the wide row's own overflow, reached only at widths where the row cannot fit.
    expect(html).not.toMatch(/\soverflow-x-auto/);
  });
});
