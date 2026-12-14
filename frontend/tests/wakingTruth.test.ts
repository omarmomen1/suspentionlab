import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../lib/api";
import { BACKEND_NEGATIVE_CACHE_MS, BACKEND_TIMEOUT_MS, probeBackend } from "../lib/health";
import {
  backendStateCopy,
  describeFailure,
  isRenderWake,
  stateFromStatus,
} from "../lib/serviceStatus";

/**
 * A free Render instance that has been idle is ASLEEP, not down. While it
 * hibernates or wakes it answers HTTP 503 with its own HTML page and
 * `x-render-routing: hibernate-pending-wake`; the API container boots in ~13 s
 * and answers ~14 s later (measured 2026-12-09 05:38Z). Everything here pins the
 * difference between that nap, an account out of runs (402), and a service that
 * is genuinely impaired, so the page stops telling people the wrong one.
 */

const WAKE_HEADERS = { "x-render-routing": "hibernate-pending-wake", "content-type": "text/html" };
const SHA = "9cdc8cae11bfb1bc98f35d278f8f1adb16246fae";

function wake(): Response {
  return new Response("<html>Application loading</html>", { status: 503, headers: WAKE_HEADERS });
}
function plain503(): Response {
  return new Response("<html>no</html>", { status: 503, headers: { "content-type": "text/html" } });
}
function alive(): Response {
  return new Response(
    JSON.stringify({ build: { commit: SHA, build_time: "2026-12-09T05:00:00Z", native_core_loaded: true } }),
    { status: 200, headers: { "content-type": "application/json" } },
  );
}

// The probe reads BACKEND_URL when the build baked no origin (as it does in
// tests), so give it one; buildInfo.test.ts does the same.
beforeEach(() => {
  process.env.BACKEND_URL = "https://backend.example.com";
});

afterEach(() => {
  delete process.env.BACKEND_URL;
  vi.unstubAllGlobals();
  vi.useRealTimers();
  vi.resetModules();
});

describe("probeBackend", () => {
  it("reads Render's hibernate 503 as asleep, not as an unreachable backend", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => wake()));
    const identity = await probeBackend("https://api.example.com");
    expect(identity.reachable).toBe(false);
    expect(identity.waking).toBe(true);
    expect(identity.error).toContain("asleep");
    expect(identity.error).toContain("hibernate-pending-wake");
  });

  it("does not call a plain 503 a nap", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => plain503()));
    const identity = await probeBackend("https://api.example.com");
    expect(identity.reachable).toBe(false);
    expect(identity.waking).toBe(false);
    expect(identity.error).toContain("returned 503");
  });

  it("keeps a healthy backend reachable and not waking", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => alive()));
    const identity = await probeBackend("https://api.example.com");
    expect(identity.reachable).toBe(true);
    expect(identity.waking).toBe(false);
    expect(identity.commit).toBe(SHA);
  });

  it("reads a probe that ran out of time as waking, not as an unreachable backend", async () => {
    // The 20 s budget expired one second before a cold container answered
    // (2026-12-10 05:06Z), and /ready called a waking service unreachable. A
    // timeout inside the wake window says the backend has not answered yet; it
    // does not say the backend is broken.
    const timeout = new Error("The operation was aborted due to timeout");
    timeout.name = "TimeoutError";
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw timeout;
      }),
    );
    const identity = await probeBackend("https://api.example.com");
    expect(identity.reachable).toBe(false);
    expect(identity.waking).toBe(true);
    expect(identity.error).toContain("still starting");
  });

  it("keeps a transport failure that is not a timeout as unavailable, not as waking", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("fetch failed");
      }),
    );
    const identity = await probeBackend("https://api.example.com");
    expect(identity.reachable).toBe(false);
    expect(identity.waking).toBe(false);
    expect(identity.error).toContain("fetch failed");
  });

  it("waits longer than the slowest measured wake, with margin", () => {
    // Slowest measured cold wake: 20.9 s, on 2026-12-10 05:06Z, up from 13-14 s
    // on 2026-12-09. A budget at or below the measurement is what turned a
    // waking backend into an "unreachable" one, so require real margin over it.
    const slowestMeasuredWakeMs = 20_900;
    expect(BACKEND_TIMEOUT_MS).toBeGreaterThanOrEqual(slowestMeasuredWakeMs * 2);
  });
});

describe("/ready keeps its 503 contract and names which 503 it is", () => {
  it("answers 503 with waking: true while the backend sleeps", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => wake()));
    vi.resetModules();
    const { GET } = await import("../app/ready/route");
    const res = await GET();
    expect(res.status).toBe(503);
    const body = await res.json();
    expect(body.ready).toBe(false);
    expect(body.waking).toBe(true);
    expect(body.backend.waking).toBe(true);
  });

  it("answers 200 and waking: false when the backend is up", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => alive()));
    vi.resetModules();
    const { GET } = await import("../app/ready/route");
    const res = await GET();
    expect(res.status).toBe(200);
    const body = await res.json();
    expect(body.ready).toBe(true);
    expect(body.waking).toBe(false);
  });

  it("does not hold a wake in the cache for the healthy TTL", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    const fetchMock = vi.fn(async () => wake());
    vi.stubGlobal("fetch", fetchMock);
    vi.resetModules();
    const { GET } = await import("../app/ready/route");
    await GET();
    await GET();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    vi.setSystemTime(Date.now() + BACKEND_NEGATIVE_CACHE_MS + 1_000);
    await GET();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});

describe("describeFailure", () => {
  it("names a 402 as quota, not as an outage", () => {
    expect(describeFailure(new ApiError("API 402 Payment Required: quota", 402, null))).toEqual({
      state: "quota",
      status: 402,
    });
  });

  it("names Render's hibernate 503 as waking", () => {
    expect(describeFailure(new ApiError("API 503 Service Unavailable", 503, "hibernate-pending-wake"))).toEqual({
      state: "waking",
      status: 503,
    });
  });

  it("keeps an impaired 503 and a 5xx as unavailable", () => {
    expect(describeFailure(new ApiError("API 503", 503, null))?.state).toBe("unavailable");
    expect(describeFailure(new ApiError("API 500", 500, null))?.state).toBe("unavailable");
  });

  it("records nothing for a plan gate, a lease refusal or a bad request", () => {
    for (const status of [401, 403, 404, 422, 429]) {
      expect(describeFailure(new ApiError(`API ${status}`, status, null))).toBeNull();
    }
  });

  it("treats a transport failure as unavailable", () => {
    expect(describeFailure(new TypeError("Failed to fetch"))).toEqual({ state: "unavailable", status: null });
  });
});

describe("the three sentences", () => {
  it("says only what is happening, in the words main chose", () => {
    expect(backendStateCopy("waking")).toBe(
      "The engineering backend is starting up. Live values will appear in a few seconds.",
    );
    expect(backendStateCopy("quota")).toBe(
      "This account has no solve runs left. Values shown are from the last run, not a new one.",
    );
    // No quota period is asserted: the counter is month-keyed, but the copy does
    // not name a window until the product decision does.
    expect(backendStateCopy("quota")).not.toMatch(/month|week|day/i);
  });

  it("says nothing is shown, rather than promising states it does not display", () => {
    // The old sentence promised "unvalidated telemetry states" and every card then showed the
    // sentence itself, so the page promised a state it never displayed.
    expect(backendStateCopy("unavailable")).toBe(
      "Engineering services did not answer, so nothing on this page is shown.",
    );
    expect(backendStateCopy("unavailable")).not.toContain("Displaying");
  });

  it("does not reuse one sentence for the nap and the outage", () => {
    const sentences = new Set([
      backendStateCopy("waking"),
      backendStateCopy("quota"),
      backendStateCopy("unavailable"),
    ]);
    expect(sentences.size).toBe(3);
    expect(backendStateCopy("waking")).not.toContain("unavailable");
    expect(backendStateCopy("quota")).not.toContain("unavailable");
  });
});

describe("isRenderWake", () => {
  it("needs both the 503 and the header", () => {
    expect(isRenderWake(503, "hibernate-pending-wake")).toBe(true);
    expect(isRenderWake(503, " HIBERNATE-PENDING-WAKE ")).toBe(true);
    expect(isRenderWake(503, null)).toBe(false);
    expect(isRenderWake(502, "hibernate-pending-wake")).toBe(false);
  });

  it("classifies only what it can name", () => {
    expect(stateFromStatus(402, null)).toBe("quota");
    expect(stateFromStatus(503, "hibernate-pending-wake")).toBe("waking");
    expect(stateFromStatus(504, null)).toBe("unavailable");
    expect(stateFromStatus(403, null)).toBeNull();
  });
});
