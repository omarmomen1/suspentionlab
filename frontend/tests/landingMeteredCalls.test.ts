/**
 * tests/landingMeteredCalls.test.ts
 *
 * Opening the studio front door "/" must not spend a solver run. Two calls the command center
 * makes are metered on the backend: POST /api/v1/models/validity and GET /api/v1/vnv/run both
 * sit behind a compute guard that meters on entry, before the handler runs, so a page that fires
 * them from a render effect charges a run per load even when the request would have failed.
 *
 * These tests hold the aggregate to that: the default path asks for neither, and only an
 * explicit includeMetered does.
 */

import { describe, it, expect, beforeEach, afterEach } from "vitest";
import { readFileSync } from "node:fs";
import { VehicleHealthApi } from "../lib/api_client";

const METERED = ["/api/v1/models/validity", "/api/v1/vnv/run"];

let calls: string[] = [];
const realFetch = globalThis.fetch;

function okResponse() {
  return {
    ok: true,
    status: 200,
    statusText: "OK",
    headers: { get: () => null },
    json: async () => ({}),
    text: async () => "",
  } as unknown as Response;
}

beforeEach(() => {
  calls = [];
  (globalThis as any).fetch = async (input: any) => {
    calls.push(typeof input === "string" ? input : String(input?.url ?? input));
    return okResponse();
  };
});

afterEach(() => {
  (globalThis as any).fetch = realFetch;
});

const meteredHits = () => calls.filter((u) => METERED.some((m) => u.includes(m)));

describe("the front door does not spend a run", () => {
  it("asks for neither metered route on the default path", async () => {
    await VehicleHealthApi.assessAggregateHealth({ modelParams: { m_s: 300, k_s: 25000, c: 2050 } });
    expect(meteredHits()).toEqual([]);
  });

  it("still loads the unmetered health data", async () => {
    // Removing the charge must not empty the card: the unmetered calls keep running.
    await VehicleHealthApi.assessAggregateHealth({ modelParams: { m_s: 300 } });
    expect(calls.length).toBeGreaterThan(0);
  });

  it("asks for both when a person explicitly asks for them", async () => {
    await VehicleHealthApi.assessAggregateHealth({ modelParams: { m_s: 300 } }, { includeMetered: true });
    const hits = meteredHits();
    expect(hits.some((u) => u.includes("/api/v1/models/validity"))).toBe(true);
    expect(hits.some((u) => u.includes("/api/v1/vnv/run"))).toBe(true);
  });
});

describe("the page wiring keeps the metered path behind a click", () => {
  const src = readFileSync(new URL("../components/CommandCenterWorkspace.tsx", import.meta.url), "utf8");

  it("mounts with the metered path off", () => {
    const mount = src.slice(src.indexOf("useEffect(() => {"));
    expect(mount.slice(0, 220)).toContain("refreshBackendData(false)");
  });

  it("has exactly one call site that asks for the metered path, and it is a click", () => {
    expect(src.match(/refreshBackendData\(true\)/g)?.length).toBe(1);
    const idx = src.indexOf("refreshBackendData(true)");
    const before = src.slice(Math.max(0, idx - 120), idx);
    expect(before).toContain("onClick");
  });
});
