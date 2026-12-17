import { describe, expect, it, vi } from "vitest";
import { runTornado, TornadoRunError, recallRun } from "../lib/tornadoRun";

/**
 * The client half of the tornado's submit-then-poll contract.
 *
 * The failure being pinned: a 24-second sweep answered the browser with an error while
 * the API finished the solve, so the answer was lost and the trial run was spent. The
 * client now keeps the run id it is given and presents it again, which is what makes a
 * retry join the run instead of paying for a second one.
 */

const CHART = {
  base_kpis: { rms_susp_travel: 1 },
  kpi_labels: { rms_susp_travel: "RMS Susp Travel (mm)" },
  sensitivities: [],
  perturbation_pct: 10,
  n_simulations: 13,
};

function json(body: unknown, status = 200, headers: Record<string, string> = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", ...headers },
  });
}

const noSleep = () => Promise.resolve();

describe("runTornado", () => {
  it("keeps the run id it is given and polls until the chart arrives", async () => {
    const seen: Array<{ path: string; runId?: string }> = [];
    const fetcher = vi.fn(async (path: string, init?: RequestInit) => {
      const headers = (init?.headers ?? {}) as Record<string, string>;
      seen.push({ path, runId: headers["X-Run-Id"] });
      if (path === "/api/v1/sensitivity") {
        return json({ run_id: "run-1", status: "queued", poll: "/api/v1/sensitivity/runs/run-1" }, 202, {
          "X-Run-Id": "run-1",
        });
      }
      return json({ run_id: "run-1", status: "completed", payload: CHART });
    });

    const { result, runId } = await runTornado(fetcher, { params: {} }, {
      authHeader: () => ({}),
      sleep: noSleep,
    });

    expect(runId).toBe("run-1");
    expect(result).toEqual(CHART);
    expect(seen.map((s) => s.path)).toEqual([
      "/api/v1/sensitivity",
      "/api/v1/sensitivity/runs/run-1",
    ]);
    expect(recallRun({ params: {} })).toBeNull();
  });

  it("presents the run id it already has, so a retry joins the run instead of opening one", async () => {
    const headersSeen: Array<Record<string, string>> = [];
    const fetcher = vi.fn(async (path: string, init?: RequestInit) => {
      headersSeen.push((init?.headers ?? {}) as Record<string, string>);
      if (path === "/api/v1/sensitivity") {
        return json({ run_id: "run-7", status: "running", poll: "/api/v1/sensitivity/runs/run-7" }, 202);
      }
      return json({ run_id: "run-7", status: "completed", payload: CHART });
    });

    await runTornado(fetcher, { params: {} }, {
      authHeader: () => ({}),
      runId: "run-7",
      sleep: noSleep,
    });

    expect(headersSeen[0]["X-Run-Id"]).toBe("run-7");
  });

  it("keeps polling through a dropped poll instead of declaring the run lost", async () => {
    let polls = 0;
    const fetcher = vi.fn(async (path: string) => {
      if (path === "/api/v1/sensitivity") {
        return json({ run_id: "run-2", status: "queued" }, 202);
      }
      polls += 1;
      if (polls === 1) throw new Error("connection reset");
      return json({ run_id: "run-2", status: "completed", payload: CHART });
    });

    const { result } = await runTornado(fetcher, { params: {} }, {
      authHeader: () => ({}),
      sleep: noSleep,
    });

    expect(result).toEqual(CHART);
    expect(polls).toBe(2);
  });

  it("reports a failed run with the API's own words and says nothing was kept", async () => {
    const fetcher = vi.fn(async (path: string) => {
      if (path === "/api/v1/sensitivity") return json({ run_id: "run-3", status: "queued" }, 202);
      return json({
        run_id: "run-3",
        status: "failed",
        error: "Our server restarted while this solve was running and the answer was lost.",
        error_kind: "instance_stopped",
      });
    });

    const error = (await runTornado(fetcher, { params: {} }, {
      authHeader: () => ({}),
      sleep: noSleep,
    }).catch((e) => e)) as TornadoRunError;

    expect(error).toBeInstanceOf(TornadoRunError);
    expect(error.kind).toBe("api");
    expect(error.message).toContain("server restarted");
  });

  it("surfaces the API's refusal as sent, so a spent trial reads as a spent trial", async () => {
    const fetcher = vi.fn(async () =>
      json({ detail: { message: "Trial simulation limit reached (50/50 runs used)." } }, 403),
    );

    const error = (await runTornado(fetcher, { params: {} }, {
      authHeader: () => ({}),
      sleep: noSleep,
    }).catch((e) => e)) as TornadoRunError;

    expect(error.kind).toBe("api");
    expect(error.status).toBe(403);
    expect(error.message).toContain("50/50");
  });

  it("refuses to pretend it can follow a run the API did not name", async () => {
    const fetcher = vi.fn(async () => json({ status: "queued" }, 202));

    await expect(
      runTornado(fetcher, { params: {} }, { authHeader: () => ({}), sleep: noSleep }),
    ).rejects.toMatchObject({ kind: "no_run_id" });
  });

  it("still understands the inline answer a caller can ask for", async () => {
    const fetcher = vi.fn(async () => json(CHART, 200, { "X-Run-Id": "run-9" }));

    const { result, runId } = await runTornado(fetcher, { params: {} }, {
      authHeader: () => ({}),
      sleep: noSleep,
    });

    expect(result).toEqual(CHART);
    expect(runId).toBe("run-9");
  });
});
