// @vitest-environment jsdom
/**
 * The report page posts create_from_run once per visit, not once per effect pass.
 *
 * The existing tests for this prove the guard object works and that the page mentions it. They
 * would pass with the guard never called, so they say nothing about the page. This one renders
 * the page, lets the load effect run a second time - which is what the workspace write does in
 * production - and counts the POSTs. It fails if the guard call is removed.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { waitFor } from "@testing-library/react";
import {
  createWorkspaceStore,
  inertPdfExportMock,
  inertPlotMock,
  nextNavigationMock,
  renderPage,
  workspaceMock,
} from "./support/pageHarness";

const createCalls: any[] = [];
const store = createWorkspaceStore();

vi.mock("next/navigation", async () => (await import("./support/pageHarness")).nextNavigationMock());
vi.mock("../contexts/WorkspaceContext", async () => (await import("./support/pageHarness")).workspaceMock(store));
vi.mock("../components/sim/Plot", async () => (await import("./support/pageHarness")).inertPlotMock());
vi.mock("../components/PDFExport", async () => (await import("./support/pageHarness")).inertPdfExportMock());

vi.mock("../lib/api_client", async (importOriginal) => {
  const actual: any = await importOriginal();
  return {
    ...actual,
    ReportsApi: {
      listRuns: async () => ({ total: 1, runs: [{ label: "run-abc" }] }),
      createReportFromRun: async (args: any) => {
        createCalls.push(args);
        return { id: "rec-1", token: "", status: "PROPOSED", hydrated: { title: "Report", run_label: "run-abc" } };
      },
      hydrateReport: async () => ({ simulation_run_id: "run-abc", doc_id: "doc-1" }),
      getReportRecord: async () => null,
    },
    SimulationApi: { ...(actual.SimulationApi || {}), run: async () => ({}) },
  };
});

describe("the report page", () => {
  beforeEach(() => {
    createCalls.length = 0;
    store.activeRunId = "";
  });

  it("posts create_from_run once when the load effect runs twice", async () => {
    const Page = (await import("../app/report/page")).default;
    renderPage(Page);

    await waitFor(() => expect(createCalls.length).toBeGreaterThan(0));
    // Give the second effect pass - triggered by the workspace write - room to happen.
    await new Promise((r) => setTimeout(r, 150));
    expect(store.activeRunId).toBe("run-abc");
    expect(createCalls.length).toBe(1);
  });
});
