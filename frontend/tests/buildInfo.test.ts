import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  buildIdentityBody,
  identityStatus,
  normaliseCommit,
  normaliseTimestamp,
  processStartedAt,
  resolveBackendOrigin,
  UNKNOWN,
} from "../lib/build-info";

const SHA = "9cdc8cae11bfb1bc98f35d278f8f1adb16246fae";

describe("build identity", () => {
  it("accepts a hex sha and refuses anything else, without echoing it", () => {
    expect(normaliseCommit(SHA)).toBe(SHA);
    expect(normaliseCommit(SHA.toUpperCase())).toBe(SHA);
    expect(normaliseCommit("main")).toBe(UNKNOWN);
    expect(normaliseCommit("")).toBe(UNKNOWN);
    expect(normaliseCommit(undefined)).toBe(UNKNOWN);
    expect(normaliseCommit("<script>alert(1)</script>")).toBe(UNKNOWN);
  });

  it("only accepts a UTC timestamp in the baked format", () => {
    expect(normaliseTimestamp("2026-12-07T02:00:50Z")).toBe("2026-12-07T02:00:50Z");
    expect(normaliseTimestamp("2026-12-07T02:00:50.123Z")).toBe(UNKNOWN);
    expect(normaliseTimestamp("yesterday")).toBe(UNKNOWN);
  });

  it("reports unverified when the artefact does not know its commit", () => {
    expect(identityStatus({ commit: SHA })).toBe("ok");
    expect(identityStatus({ commit: "unknown" })).toBe("unverified");
    expect(identityStatus({})).toBe("unverified");
  });

  it("derives the backend origin the /api rewrite uses", () => {
    expect(resolveBackendOrigin({ backend_origin: "https://api.example.com/" })).toBe("https://api.example.com");
    expect(resolveBackendOrigin({ backend_origin: "https://api.example.com/api/v1" })).toBe("https://api.example.com");
    expect(resolveBackendOrigin({ backend_origin: "" }, "https://env.example.com/api")).toBe("https://env.example.com");
    expect(resolveBackendOrigin({ backend_origin: "https://baked.example.com" }, "https://env.example.com")).toBe(
      "https://baked.example.com",
    );
    expect(resolveBackendOrigin({})).toBe("");
  });

  it("derives process start from uptime, not from module load", () => {
    const now = Date.parse("2026-12-07T03:00:00Z");
    expect(processStartedAt(now, 600)).toBe("2026-12-07T02:50:00Z");
  });

  it("is explicit about an unknown build instead of returning a healthy-looking body", () => {
    const body = buildIdentityBody({ commit: "unknown", built_at: "2026-12-07T02:00:50Z" }, { nowMs: 0, uptimeSeconds: 5 });
    expect(body.status).toBe("unverified");
    expect(body.commit).toBe(UNKNOWN);
    expect(body.detail).toContain("RENDER_GIT_COMMIT");
  });
});

describe("GET /health", () => {
  const backendBody = {
    status: "alive",
    build: { commit: SHA, build_time: "2026-12-07T02:00:50Z", native_core_loaded: true },
  };

  beforeEach(() => {
    vi.resetModules();
    // The generated record has no backend_origin in a test build; the runtime env
    // is the fallback the route uses, so point it at a backend for these cases.
    process.env.BACKEND_URL = "https://backend.example.com";
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    delete process.env.BACKEND_URL;
  });

  it("answers 200 with the baked commit and the backend build block", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify(backendBody), { status: 200, headers: { "content-type": "application/json" } })),
    );
    const { GET } = await import("../app/health/route");
    const res = await GET();
    expect(res.status).toBe(200);
    expect(res.headers.get("cache-control")).toBe("no-store");
    const body = await res.json();
    expect(body.commit).toMatch(/^[0-9a-f]{7,64}$/);
    expect(body.status).toBe("ok");
    expect(typeof body.built_at).toBe("string");
    expect(typeof body.started_at).toBe("string");
    expect(body.backend.reachable).toBe(true);
    expect(body.backend.commit).toBe(SHA);
    expect(body.backend.native_core_loaded).toBe(true);
  });

  it("still answers 200 when the backend is down, and says so", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new Error("connect ECONNREFUSED");
      }),
    );
    const { GET } = await import("../app/health/route");
    const res = await GET();
    expect(res.status).toBe(200);
    const body = await res.json();
    expect(body.backend.reachable).toBe(false);
    expect(body.backend.error).toContain("ECONNREFUSED");
  });

  it("answers 503 from /ready when the backend is unreachable", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new Error("connect ECONNREFUSED");
      }),
    );
    const { GET } = await import("../app/ready/route");
    const res = await GET();
    expect(res.status).toBe(503);
    const body = await res.json();
    expect(body.ready).toBe(false);
  });
});
