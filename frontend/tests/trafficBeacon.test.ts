import { describe, it, expect } from "vitest";
import {
  EXCLUDED_PATH_PREFIXES,
  buildPageViewPayload,
  externalReferrerHost,
  getOrCreateSessionId,
  readSourceTag,
  shouldTrackPath,
} from "../lib/trafficBeacon";

describe("traffic beacon: which arrivals are counted", () => {
  it("counts ordinary pages", () => {
    for (const path of ["/", "/quarter-car", "/pricing", "/docs/aero-model", "/lap-sim"]) {
      expect(shouldTrackPath(path)).toBe(true);
    }
  });

  it("never counts the telemetry page, where the file must not leave the browser", () => {
    expect(shouldTrackPath("/telemetry")).toBe(false);
    expect(shouldTrackPath("/telemetry/")).toBe(false);
    expect(shouldTrackPath("/telemetry/correlation")).toBe(false);
    // A page whose name merely starts with the same letters is still counted.
    expect(shouldTrackPath("/telemetry-docs")).toBe(true);
  });

  it("never counts the dashboard itself or API routes", () => {
    expect(shouldTrackPath("/admin/traffic")).toBe(false);
    expect(shouldTrackPath("/api/v1/simulate")).toBe(false);
    expect(shouldTrackPath("/_next/static/chunk.js")).toBe(false);
  });

  it("refuses a path that is not site-relative", () => {
    expect(shouldTrackPath("")).toBe(false);
    expect(shouldTrackPath("quarter-car")).toBe(false);
  });

  it("keeps the excluded list in one place", () => {
    expect(EXCLUDED_PATH_PREFIXES).toContain("/telemetry");
  });
});

describe("traffic beacon: source tags", () => {
  it("reads and normalises a ref tag", () => {
    expect(readSourceTag("?ref=Reddit-Miata")).toBe("reddit-miata");
    expect(readSourceTag("ref=miata.net")).toBe("miata.net");
  });

  it("returns null when there is no tag", () => {
    expect(readSourceTag("")).toBeNull();
    expect(readSourceTag("?utm_source=x")).toBeNull();
    expect(readSourceTag("?ref=!!!")).toBeNull();
  });

  it("caps a long tag at the length the API stores", () => {
    expect(readSourceTag(`?ref=${"a".repeat(200)}`)?.length).toBe(64);
  });
});

describe("traffic beacon: referrer", () => {
  it("keeps the host and drops the rest of the URL", () => {
    expect(externalReferrerHost("https://www.reddit.com/r/Miata/comments/x/?q=private+search", "suspensionlab-studio.onrender.com"))
      .toBe("www.reddit.com");
  });

  it("ignores our own host and an empty referrer", () => {
    expect(externalReferrerHost("https://suspensionlab-studio.onrender.com/pricing", "suspensionlab-studio.onrender.com"))
      .toBeNull();
    expect(externalReferrerHost("", "example.com")).toBeNull();
  });
});

describe("traffic beacon: session id", () => {
  function memoryStorage(): Storage {
    const map = new Map<string, string>();
    return {
      get length() { return map.size; },
      clear: () => map.clear(),
      getItem: (k: string) => map.get(k) ?? null,
      key: (i: number) => Array.from(map.keys())[i] ?? null,
      removeItem: (k: string) => { map.delete(k); },
      setItem: (k: string, v: string) => { map.set(k, v); },
    } as Storage;
  }

  it("reuses one id for the tab instead of minting a new one per page", () => {
    const storage = memoryStorage();
    const first = getOrCreateSessionId(storage);
    const second = getOrCreateSessionId(storage);
    expect(first).toBeTruthy();
    expect(second).toBe(first);
  });

  it("survives storage being unavailable", () => {
    expect(getOrCreateSessionId(undefined)).toBeNull();
    const broken = { getItem: () => { throw new Error("denied"); } } as unknown as Storage;
    expect(getOrCreateSessionId(broken)).toBeNull();
  });
});

describe("traffic beacon: payload", () => {
  it("sends the path, the tag, the referring host and the tab id, and nothing else", () => {
    const payload = buildPageViewPayload({
      pathname: "/quarter-car/",
      search: "?ref=reddit&utm_source=x",
      referrer: "https://www.reddit.com/r/Miata/",
      selfHost: "suspensionlab-studio.onrender.com",
      sessionId: "tab-id",
    });
    expect(payload).toEqual({
      path: "/quarter-car",
      source: "reddit",
      referrer_host: "www.reddit.com",
      session: "tab-id",
    });
    // No address, no user agent, no query string beyond the tag.
    expect(Object.keys(payload).sort()).toEqual(["path", "referrer_host", "session", "source"]);
  });
});
