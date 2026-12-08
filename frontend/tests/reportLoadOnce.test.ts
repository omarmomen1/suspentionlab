import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

import { createRunLoadGuard } from "../lib/reportLoadOnce";

/**
 * The report page posts create_from_run twice per visit. These are count specs:
 * the number of POSTs per load, not the presence of one.
 */

describe("report page creates one report per run per visit", () => {
  it("posts once when the load effect runs twice, as production does", async () => {
    const guard = createRunLoadGuard();
    const posts: string[] = [];

    // The page's effect: skip a run that is already loaded, else post and mark it.
    // Production 2026-12-08 08:40:56Z and 08:40:57Z were the two passes below.
    const effectPass = async (queryRunId: string, resolvedRunId: string) => {
      if (queryRunId && guard.hasRun(queryRunId)) return;
      posts.push(resolvedRunId);
      guard.mark(resolvedRunId);
    };

    await effectPass("", "RUN-66B0A801"); // no ?run_id, the newest run wins
    await effectPass("RUN-66B0A801", "RUN-66B0A801"); // setSimulation changed queryRunId

    expect(posts).toHaveLength(1);
    expect(posts[0]).toBe("RUN-66B0A801");
  });

  it("still posts for a different run, and for the same run against a new baseline", async () => {
    const guard = createRunLoadGuard();
    const posts: string[] = [];

    const load = async (runId: string, baselineId = "") => {
      if (guard.hasRun(runId) && guard.loaded().includes(`${runId}|${baselineId}`)) return;
      posts.push(`${runId}|${baselineId}`);
      guard.mark(runId, baselineId);
    };

    await load("RUN-A");
    await load("RUN-A"); // second pass for the same run: no second POST
    expect(posts).toHaveLength(1);

    await load("RUN-B");
    await load("RUN-A", "RUN-B"); // an explicit comparison is a new report
    expect(posts).toHaveLength(3);
  });

  it("does not mark a run whose load failed, so a retry still posts", async () => {
    const guard = createRunLoadGuard();
    let posts = 0;

    const load = async (runId: string, fail = false) => {
      if (guard.hasRun(runId)) return;
      posts += 1;
      if (fail) return; // throw before the mark, as the page does
      guard.mark(runId);
    };

    await load("RUN-A", true);
    await load("RUN-A");
    await load("RUN-A");
    expect(posts).toBe(2);
    expect(guard.hasRun("RUN-A")).toBe(true);
  });

  it("keeps the page to a single create_from_run call site behind the guard", () => {
    const src = readFileSync(new URL("../app/report/page.tsx", import.meta.url), "utf8");
    expect(src.match(/createReportFromRun/g) ?? []).toHaveLength(1);
    expect(src).toContain("createRunLoadGuard");
    expect(src).toContain("runLoadGuard.current.hasRun(");
    expect(src).toContain("runLoadGuard.current.mark(");
  });
});
