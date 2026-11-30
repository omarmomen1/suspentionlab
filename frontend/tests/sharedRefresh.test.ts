import { describe, it, expect, vi, afterEach } from "vitest";
import { tryRefreshSession } from "../lib/api";

// Wave 57: concurrent refresh callers must share ONE POST /auth/refresh. Two requests with the same
// cookie make the server treat the second as a replay and revoke all sessions.
describe("shared session refresh", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("sends a single refresh request for concurrent callers", async () => {
    let resolveFetch: (r: Response) => void = () => {};
    const fetchMock = vi.fn(
      () => new Promise<Response>((resolve) => { resolveFetch = resolve; }),
    );
    vi.stubGlobal("window", {});
    vi.stubGlobal("fetch", fetchMock);

    const a = tryRefreshSession();
    const b = tryRefreshSession();
    const c = tryRefreshSession();
    resolveFetch(new Response("{}", { status: 200 }));

    expect(await Promise.all([a, b, c])).toEqual([true, true, true]);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("allows a new refresh after the first one settled", async () => {
    const fetchMock = vi.fn(async () => new Response("{}", { status: 401 }));
    vi.stubGlobal("window", {});
    vi.stubGlobal("fetch", fetchMock);
    expect(await tryRefreshSession()).toBe(false);
    expect(await tryRefreshSession()).toBe(false);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
