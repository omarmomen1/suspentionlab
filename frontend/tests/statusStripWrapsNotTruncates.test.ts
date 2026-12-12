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

  it("does not put the strip back on a sideways scroll", () => {
    // A horizontal scroll hides a value behind a gesture nothing announces, and the row looked
    // finished where it stopped. Wrapping costs height; a clip costs the reader the value.
    expect(render()).not.toContain("overflow-x-auto");
  });
});
