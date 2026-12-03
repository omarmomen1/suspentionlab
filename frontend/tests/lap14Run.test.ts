import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import {
  LapRunError,
  SYNC_RUN_LIMIT_S,
  TRACK_LARGEST_MEASURED_M,
  runLap14,
  type AuthFetcher,
} from "../lib/v2/lap14";

const body = { length: 1210, radius: 60, corner_start: 200, corner_end: 400 };

async function expectLapRunError(promise: Promise<unknown>): Promise<LapRunError> {
  try {
    await promise;
  } catch (e) {
    if (e instanceof LapRunError) return e;
    throw e;
  }
  throw new Error("expected the run to throw a LapRunError");
}

describe("runLap14 over-limit answers", () => {
  it("names the request limit when the platform answers 504", async () => {
    const fetcher: AuthFetcher = async () => new Response("", { status: 504 });
    const err = await expectLapRunError(runLap14(fetcher, body));
    expect(err.status).toBe(504);
    expect(err.message).toContain(`${SYNC_RUN_LIMIT_S} s request limit`);
  });

  it("says the platform dropped the request on a bare 502, and names the measured track", async () => {
    const fetcher: AuthFetcher = async () => new Response("", { status: 502 });
    const err = await expectLapRunError(runLap14(fetcher, body));
    expect(err.status).toBe(502);
    expect(err.message).toContain("502");
    expect(err.message).toContain("not a solver verdict");
    expect(err.message).toContain(`${TRACK_LARGEST_MEASURED_M} m`);
    expect(err.message).toContain("Shorten the track");
  });

  it("keeps the status and the server's detail for a rejected run", async () => {
    const fetcher: AuthFetcher = async () => new Response("bad request", { status: 400 });
    const err = await expectLapRunError(runLap14(fetcher, body));
    expect(err.status).toBe(400);
    expect(err.message).toContain("rejected before it started");
    expect(err.message).toContain("bad request");
  });
});

describe("runLap14 without an HTTP answer", () => {
  it("turns a dropped connection into a status-0 error that says no status arrived", async () => {
    const fetcher: AuthFetcher = async () => {
      throw new TypeError("Failed to fetch");
    };
    const err = await expectLapRunError(runLap14(fetcher, body));
    expect(err.status).toBe(0);
    expect(err.message).toContain("without an HTTP status");
    expect(err.message).toContain("connection to the server dropped");
    expect(err.message).toContain("Retry");
    expect(err.message).not.toContain("Failed to fetch");
  });

  it("ends in a timeout state when the request outlives the client limit", async () => {
    const fetcher: AuthFetcher = (_url, options) =>
      new Promise<Response>((_resolve, reject) => {
        options?.signal?.addEventListener("abort", () => reject(new Error("aborted")));
      });
    const err = await expectLapRunError(runLap14(fetcher, body, undefined, { clientTimeoutS: 0.05 }));
    expect(err.status).toBe(0);
    expect(err.message).toContain("client limit");
    expect(err.message).toContain("may still be running server-side");
  });

  it("resolves a synchronous 200 payload", async () => {
    const fetcher: AuthFetcher = async () =>
      new Response(JSON.stringify({ total_time_s: 96.1, telemetry: {} }), { status: 200 });
    const res = await runLap14(fetcher, body);
    expect(res.total_time_s).toBeCloseTo(96.1, 3);
  });
});

describe("14dof page run states", () => {
  const src = readFileSync(join(__dirname, "../app/14dof/page.tsx"), "utf8");

  it("states the measured track instead of a ceiling the solver does not enforce", () => {
    expect(src).toContain("TRACK_LARGEST_MEASURED_M");
    expect(src).not.toContain("TRACK_CEILING_M");
    expect(src).toContain("finished in 96 s of wall time");
    expect(src).toContain("77.06 s lap time");
  });

  it("does not claim a 4000 m lap was cut off", () => {
    expect(src).not.toContain("103 s");
    expect(src).not.toContain("gateway error");
  });

  it("has a retry control and a distinct timeout state", () => {
    expect(src).toContain("data-testid={`run-${err.kind}`}");
    expect(src).toContain("No result: the request ended without an answer");
    expect(src).toContain("Retry");
  });

  it("shows elapsed time while a run is in flight", () => {
    expect(src).toContain("elapsedS");
    expect(src).toContain("RUN_CLIENT_TIMEOUT_S");
  });
});
