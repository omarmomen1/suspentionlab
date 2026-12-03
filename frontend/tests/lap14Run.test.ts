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

describe("14dof page track limit text", () => {
  const src = readFileSync(join(__dirname, "../app/14dof/page.tsx"), "utf8");

  it("states the measured track instead of a ceiling the solver does not enforce", () => {
    expect(src).toContain("TRACK_LARGEST_MEASURED_M");
    expect(src).not.toContain("TRACK_CEILING_M");
    expect(src).toContain("completed in 96 s");
  });

  it("warns above the largest measured track, not above 300 m", () => {
    expect(src).toContain("largest track measured to complete in one request");
  });
});
