// @vitest-environment jsdom
/**
 * The report page is proved to create one report per visit, not just wired to.
 *
 * The four tests in reportLoadOnce.test.ts exercise the guard object itself and read the page's
 * source; none of them would fail if the page stopped asking the guard. This one renders the page,
 * lets it do what production does - the load writes the active run into the workspace context,
 * which changes queryRunId and runs the load effect a second time - and counts the POSTs.
 *
 * Production on 2026-12-08 logged two create_from_run calls one second apart for the same report.
 */
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, waitFor } from "@testing-library/react";

const spies = vi.hoisted(() => ({
  createReportFromRun: vi.fn(),
  listRuns: vi.fn(),
  getReportRecord: vi.fn(),
  hydrateReport: vi.fn(),
  guardHasRunCalls: 0,
}));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(""),
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn(), prefetch: vi.fn() }),
}));

vi.mock("../lib/api_client", () => ({
  ReportsApi: {
    listRuns: spies.listRuns,
    createReportFromRun: spies.createReportFromRun,
    getReportRecord: spies.getReportRecord,
    hydrateReport: spies.hydrateReport,
    shareReportToken: vi.fn(),
    updateReportStatus: vi.fn(),
  },
  SimulationApi: { runBenchmark: vi.fn() },
}));

// The guard is counted rather than stubbed: hasRun is only ever called by a later effect pass
// asking whether this run is already loaded, so a non-zero count is the proof that the second
// pass happened in this render.
vi.mock("../lib/reportLoadOnce", async (importOriginal) => {
  const real = await importOriginal<typeof import("../lib/reportLoadOnce")>();
  return {
    ...real,
    createRunLoadGuard: () => {
      const guard = real.createRunLoadGuard();
      return {
        ...guard,
        hasRun: (runId: string) => {
          spies.guardHasRunCalls += 1;
          return guard.hasRun(runId);
        },
      };
    },
  };
});

vi.mock("../components/sim/Plot", () => ({ default: () => React.createElement("div") }));
vi.mock("../components/PDFExport", () => ({ default: () => React.createElement("button", null, "PDF") }));
vi.mock("../components/sim/ModalHost", () => ({ alertModal: vi.fn() }));

import ReportDashboardPage from "../app/report/page";
import { WorkspaceProvider } from "../contexts/WorkspaceContext";

const RUN = "RUN-66B0A801";

function mount() {
  return render(React.createElement(WorkspaceProvider, null, React.createElement(ReportDashboardPage)));
}

describe("a visit to /report creates one report", () => {
  beforeEach(() => {
    spies.guardHasRunCalls = 0;
    spies.listRuns.mockReset().mockResolvedValue({ total: 1, runs: [{ label: RUN }] });
    spies.getReportRecord.mockReset().mockResolvedValue(null);
    spies.hydrateReport.mockReset();
    spies.createReportFromRun.mockReset().mockResolvedValue({
      id: "REP-1",
      token: "",
      status: "PROPOSED",
      doc_id: "DOC-1",
      hydrated: { params: {}, result: {}, metrics: {}, plot_data: {}, run_id: RUN, doc_id: "DOC-1" },
    });
  });

  afterEach(cleanup);

  it("posts create_from_run once when the load effect runs a second time", async () => {
    mount();

    await waitFor(() => expect(spies.createReportFromRun).toHaveBeenCalledTimes(1));

    // The load writes the active run into the workspace, the page re-renders with a new queryRunId,
    // and the effect runs again. Wait for the second pass rather than for a fixed interval: hasRun
    // is called synchronously at the top of that pass, so its first call is the moment the pass
    // happened, and nothing after it can post for this run. If the guard is removed the wait expires
    // and the count below is the failure worth reading - a false red, not a false green.
    await waitFor(() => expect(spies.guardHasRunCalls).toBeGreaterThan(0), { timeout: 2000, interval: 20 })
      .catch(() => undefined);

    // The count first: it is the claim. The guard count below shows the second pass really ran,
    // so a one here is a refusal to post twice and not a missing pass.
    expect(spies.createReportFromRun).toHaveBeenCalledTimes(1);
    expect(spies.guardHasRunCalls).toBeGreaterThan(0);
    expect(spies.createReportFromRun.mock.calls[0][0]).toMatchObject({ simulation_run_id: RUN });
  });
});
