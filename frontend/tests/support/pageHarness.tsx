/**
 * Shared scaffolding for rendering a studio page inside a test.
 *
 * The suite runs in vitest's `node` environment by default. A test file that renders a page
 * opts into jsdom with a single comment on its first line:
 *
 *     // @vitest-environment jsdom
 *
 * Everything a page reaches outside itself - the router, the workspace context, the chart
 * renderer, the API module - is stubbed here rather than copied into each test, so a page test
 * is one import and four vi.mock lines instead of forty.
 *
 * Adding a fifth mock: export a factory from this file that returns the module's shape, and in
 * the test write
 *
 *     vi.mock("../components/SomeHeavyThing", async () => (await import("./support/pageHarness")).someHeavyThingMock());
 *
 * The dynamic import inside the factory is required: vi.mock calls are hoisted above imports, so
 * a factory may not close over a binding imported at the top of the test file.
 */
import React from "react";
import { render, type RenderResult } from "@testing-library/react";

/** The slice of WorkspaceContext a page reads: the active run, and the setter that writes it. */
export type WorkspaceStore = { activeRunId: string };

export function createWorkspaceStore(activeRunId = ""): WorkspaceStore {
  return { activeRunId };
}

/**
 * A workspace context that behaves like the real one where it matters: writing the active run
 * changes what the next render reads. That is what makes a page's load effect run a second time,
 * which is the thing the report-page test exists to observe.
 */
export function workspaceMock(store: WorkspaceStore) {
  return {
    useWorkspace: () => ({
      simulation: { ...store },
      setSimulation: (patch: { activeRunId?: string } | null | undefined) => {
        if (patch && typeof patch.activeRunId === "string") store.activeRunId = patch.activeRunId;
      },
    }),
  };
}

/** next/navigation with a fixed query string. `search` is what useSearchParams parses. */
export function nextNavigationMock(search = "") {
  return {
    useSearchParams: () => new URLSearchParams(search),
    useRouter: () => ({ push() {}, replace() {}, prefetch() {}, back() {} }),
    usePathname: () => "/",
  };
}

/** The chart renderer draws to a canvas; nothing under test needs it to. */
export function inertPlotMock() {
  return { default: () => React.createElement("div", { "data-testid": "plot" }) };
}

/** PDF export pulls a browser-only library at import time. */
export function inertPdfExportMock() {
  return { default: () => React.createElement("div", { "data-testid": "pdf" }) };
}

export function renderPage(Page: React.ComponentType): RenderResult {
  return render(React.createElement(Page));
}
