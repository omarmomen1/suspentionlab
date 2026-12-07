import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";
import { createRunGate, runHandlingAnalysis } from "../lib/handlingRun";

/**
 * One press of "Solve Handling" is one action and one charge.
 *
 * The diagram call opens the run and the server names it in `run_id`. The scenario and
 * the comparison are the same action, so they must carry that id back. If the thread
 * breaks, the server opens a fresh run for each of them and the trial counter drops by
 * three for one press, which is exactly the defect these tests exist to stop.
 */
function harness(diagramRunId: string | null) {
  const gate = createRunGate();
  const sent: { call: string; runId?: string | null }[] = [];
  const runsSeen: (string | null)[] = [];
  const noop = () => {};

  const run = runHandlingAnalysis<string>({
    gate,
    params: "car",
    api: {
      diagram: () => Promise.resolve({ diagram: "d", run_id: diagramRunId }),
      scenario: (_p, runId) => {
        sent.push({ call: "scenario", runId });
        return Promise.resolve("s");
      },
      compare: (_p, runId) => {
        sent.push({ call: "compare", runId });
        return Promise.resolve("c");
      },
    },
    set: {
      running: noop,
      diagram: noop,
      validity: noop,
      provenance: noop,
      warnings: noop,
      scenario: noop,
      comparison: noop,
    },
    onRunId: (id) => runsSeen.push(id),
    onSolved: noop,
    onError: noop,
  });

  return { run, sent, runsSeen };
}

describe("one action, one run", () => {
  it("the scenario and the comparison carry the run id the diagram opened", async () => {
    const h = harness("run-abc");
    await h.run;

    expect(h.sent).toEqual([
      { call: "scenario", runId: "run-abc" },
      { call: "compare", runId: "run-abc" },
    ]);
  });

  it("the page is told the run id, so later calls of the same action can join it", async () => {
    const h = harness("run-abc");
    await h.run;

    expect(h.runsSeen).toEqual(["run-abc"]);
  });

  it("an answer that opened no run (an account that is not metered) sends no id and is not invented", async () => {
    const h = harness(null);
    await h.run;

    expect(h.sent).toEqual([
      { call: "scenario", runId: null },
      { call: "compare", runId: null },
    ]);
    expect(h.runsSeen).toEqual([null]);
  });
});

describe("an edit does not spend a run", () => {
  // The page used to re-solve on a debounce after every input change, which charged the
  // trial for the app's own decision to recompute while someone was still typing.
  const page = readFileSync(new URL("../app/handling/page.tsx", import.meta.url), "utf8");

  it("the handling page does not schedule a solve on an input change", () => {
    expect(page).not.toContain("solveDebounceMs");
    // Two call sites only: the mount policy (off for this page) and the button. No timer.
    expect(page.match(/runFullAnalysis\(\)/g) ?? []).toHaveLength(2);
    expect(page).not.toContain("setTimeout(() => {\n      runFullAnalysis");
  });

  it("an edit says the results are behind the inputs instead", () => {
    expect(page).toContain('data-testid="unsolved-changes-note"');
  });
});
