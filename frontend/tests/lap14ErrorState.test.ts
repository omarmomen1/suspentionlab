import { describe, expect, it } from "vitest";
import { LapRunError, classifyLapFailure, runLap14, type Lap14Payload } from "../lib/v2/lap14";

/**
 * The page used to call every failure "the solver failed before it returned a
 * result". These tests pin the three shapes apart, using the responses that
 * actually occurred on production on 2026-12-06:
 *
 * - the studio's proxy dropping the request: HTTP 500, text/plain, the 21-byte
 *   body "Internal Server Error", after 30.46 s, while the API returned 200 to
 *   the same request 126 s later;
 * - the API raising an error of its own: HTTP 500, application/json, {detail};
 * - a gateway in front of the API: 502/503/504.
 */

function response(body: string, status: number, contentType: string): Response {
  return new Response(body, { status, headers: { "content-type": contentType } });
}

function fakeFetcher(...responses: Response[]): (url: string) => Promise<Response> {
  let i = 0;
  return async () => responses[Math.min(i++, responses.length - 1)];
}

async function failure(p: Promise<unknown>): Promise<LapRunError> {
  try {
    await p;
  } catch (e) {
    if (e instanceof LapRunError) return e;
    throw e;
  }
  throw new Error("expected the call to fail");
}

describe("classifyLapFailure", () => {
  it("reads the studio proxy's 500 as a transport cutoff, not a solver failure", async () => {
    const f = await classifyLapFailure(response("Internal Server Error", 500, "text/plain"), 30460);
    expect(f.kind).toBe("transport_cutoff");
    expect(f.status).toBe(500);
    expect(f.apiDetail).toBeNull();
    expect(f.message).toContain("30.5 s");
    expect(f.message).toContain("proxy");
    expect(f.message).toContain("Internal Server Error");
    expect(f.message).toContain("did not report a failure");
    expect(f.message.toLowerCase()).not.toContain("solver failed");
  });

  it("reads a JSON detail from the API as the API's own error and quotes it", async () => {
    const detail = "Simulation failed due to numerical convergence or invalid input parameters.";
    const f = await classifyLapFailure(response(JSON.stringify({ detail }), 500, "application/json"), 4100);
    expect(f.kind).toBe("api_error");
    expect(f.apiDetail).toBe(detail);
    expect(f.message).toContain(detail);
    expect(f.message).toContain("The API reported an error");
  });

  it("reads a 422 with a detail as a rejection before the run started", async () => {
    const f = await classifyLapFailure(response(JSON.stringify({ detail: "Invalid track" }), 422, "application/json"), 900);
    expect(f.kind).toBe("rejected");
    expect(f.message).toContain("rejected this run before it started");
    expect(f.message).toContain("Invalid track");
  });

  it("keeps gateway cutoffs apart from both the API and the proxy", async () => {
    for (const status of [502, 503, 504]) {
      const f = await classifyLapFailure(response("<html>Bad Gateway</html>", status, "text/html"), 30000);
      expect(f.kind).toBe("gateway_cutoff");
      expect(f.message).toContain(`HTTP ${status}`);
      expect(f.message).toContain("did not report a failure");
    }
  });

  it("never claims a solver failure for a 500 with no API detail", async () => {
    const f = await classifyLapFailure(response("", 500, "text/plain"), 1200);
    expect(f.kind).toBe("transport_cutoff");
    expect(f.message).not.toContain("solver failed");
  });
});

describe("runLap14", () => {
  it("reports the production 500 as a transport cutoff after the wait", async () => {
    const e = await failure(
      runLap14(fakeFetcher(response("Internal Server Error", 500, "text/plain")), { solver_mode: "DYNAMIC" }),
    );
    expect(e.kind).toBe("transport_cutoff");
    expect(e.message).not.toContain("solver failed");
  });

  it("reports a request that never answered as a network error", async () => {
    const fetcher = async () => {
      throw new TypeError("Failed to fetch");
    };
    const e = await failure(runLap14(fetcher, { solver_mode: "DYNAMIC" }));
    expect(e.kind).toBe("network_error");
    expect(e.message).toContain("Failed to fetch");
    expect(e.message).not.toContain("solver failed");
  });

  it("refuses a 202 that carries no run id", async () => {
    const e = await failure(runLap14(fakeFetcher(response("{}", 202, "application/json")), {}));
    expect(e.kind).toBe("no_run_id");
  });

  it("follows a 202 to a finished payload", async () => {
    const payload: Lap14Payload = { total_time_s: 41.2, telemetry: { unsprung_travel_fl_mm: [0, 1] } };
    const fetcher = fakeFetcher(
      response(JSON.stringify({ run_id: "run-1" }), 202, "application/json"),
      response(JSON.stringify({ status: "running" }), 200, "application/json"),
      response(JSON.stringify({ status: "completed", payload }), 200, "application/json"),
    );
    const out = await runLap14(fetcher, {});
    expect(out.total_time_s).toBe(41.2);
  });

  it("quotes the API when the polled run failed on the API side", async () => {
    const fetcher = fakeFetcher(
      response(JSON.stringify({ run_id: "run-2" }), 202, "application/json"),
      response(JSON.stringify({ status: "failed", error: "Tire model invalid state" }), 200, "application/json"),
    );
    const e = await failure(runLap14(fetcher, {}));
    expect(e.kind).toBe("api_error");
    expect(e.apiDetail).toBe("Tire model invalid state");
    expect(e.message).toContain("Tire model invalid state");
  });

  it("does not call a missing run record a solver failure", async () => {
    const fetcher = fakeFetcher(
      response(JSON.stringify({ run_id: "run-3" }), 202, "application/json"),
      response(JSON.stringify({ detail: "Job not found" }), 404, "application/json"),
    );
    const e = await failure(runLap14(fetcher, {}));
    expect(e.kind).toBe("api_error");
    expect(e.message).toContain("no record of run run-3");
    expect(e.message).not.toContain("solver failed");
  });

  it("returns a synchronous payload unchanged", async () => {
    const payload: Lap14Payload = { total_time_s: 12.5, telemetry: { pitch_deg: [0, 1] } };
    const out = await runLap14(fakeFetcher(response(JSON.stringify(payload), 200, "application/json")), {});
    expect(out).toEqual(payload);
  });
});

describe("a sleeping backend is not a gateway failure", () => {
  it("names Render's hibernation 503 as the API being asleep", async () => {
    const res = new Response("<html>Application loading</html>", {
      status: 503,
      headers: { "x-render-routing": "hibernate-pending-wake", "content-type": "text/html" },
    });
    const f = await classifyLapFailure(res, 2400);
    expect(f.kind).toBe("backend_waking");
    expect(f.status).toBe(503);
    expect(f.message).toContain("asleep");
    expect(f.message).toContain("hibernate-pending-wake");
    expect(f.message).not.toContain("gateway");
    expect(f.message).not.toContain("solver failed");
  });

  it("keeps a plain 503 as a gateway cutoff", async () => {
    const f = await classifyLapFailure(response("<html>no</html>", 503, "text/html"), 2400);
    expect(f.kind).toBe("gateway_cutoff");
  });
});
