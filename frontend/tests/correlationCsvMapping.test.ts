import { describe, it, expect, vi, afterEach } from "vitest";
import contract from "../lib/channelContract.json";
import { parseTelemetryCsv } from "../lib/telemetryCsv";
import { CorrelationApi } from "../lib/api_client";

/**
 * The correlation page reads the CSV in the browser and posts the channels it found.
 * These tests assert on that posted body, because that is what the backend sees.
 */

function csv(header: string, rows: number = 40): string {
  const names = header.split(",").map((h) => h.trim().toLowerCase());
  const valueFor = (name: string, t: string): string => {
    if (name.startsWith("time")) return t;
    if (name.startsWith("g_lat")) return "1.2";
    if (name.startsWith("speed")) return "180";
    if (name.startsWith("susptravel")) return "15.5";
    if (name.startsWith("brakepress")) return "12";
    if (name.startsWith("throttle")) return "50";
    return "30";
  };
  const lines = [header];
  for (let i = 0; i < rows; i++) {
    const t = (i * 0.01).toFixed(2);
    lines.push(names.map((n) => valueFor(n, t)).join(","));
  }
  return lines.join("\n");
}

async function postedBody(text: string): Promise<Record<string, number[]>> {
  const parsed = parseTelemetryCsv(text);
  const bodies: any[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (_url: any, init: any) => {
      bodies.push(JSON.parse(init.body));
      return {
        ok: true,
        status: 200,
        headers: { get: () => null },
        json: async () => ({ events_count: 0, events: [] }),
        text: async () => "{}",
      } as any;
    })
  );
  await CorrelationApi.detectEvents(parsed.channels);
  return bodies[0].telemetry_data;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("correlation CSV header mapping", () => {
  it("posts canonical channel names and converted values for an export-style header", async () => {
    // Unit in every name, time column not first, exactly as MoTeC and AiM write it.
    const body = await postedBody(csv("G_Lat (g),Speed (km/h),Time (s),SuspTravel_FL (mm),BrakePress_F (bar),ThrottlePos (%)"));
    const keys = Object.keys(body);
    for (const k of ["time", "speed", "lat_g", "damper_fl", "brake_bar", "throttle_pct"]) {
      expect(keys).toContain(k);
    }
    // No raw header slug may reach the API: that is what the backend silently dropped.
    // Every posted key must be one the contract names.
    const contractKeys = new Set(
      Object.values((contract as { channels: Record<string, { api_key: string }> }).channels).map((c) => c.api_key)
    );
    expect(keys.filter((k) => !contractKeys.has(k))).toEqual([]);
    expect(body.speed[0]).toBeCloseTo(50, 6); // 180 km/h, not 180 m/s
    expect(body.lat_g[0]).toBeCloseTo(1.2, 6);
    expect(body.time[0]).toBe(0);
  });

  it("leaves columns that are already in the canonical unit untouched", async () => {
    const body = await postedBody(csv("Time (s),SuspTravel_FL (mm),BrakePress_F (bar),Speed (m/s)"));
    expect(body.damper_fl[0]).toBe(15.5); // mm stays mm
    expect(body.brake_bar[0]).toBe(12); // bar stays bar
    expect(body.speed[0]).toBe(180); // m/s stays m/s
  });

  it("converts miles per hour", async () => {
    const body = await postedBody(csv("Time (s),Speed (mph)"));
    expect(body.speed[0]).toBeCloseTo(180 * 0.44704, 6);
  });

  it("rejects a column it cannot place instead of posting an invented channel name", async () => {
    const parsed = parseTelemetryCsv(csv("Time (s),Speed (km/h),Ambient Temp (C)"));
    expect(Object.keys(parsed.channels)).not.toContain("ambient_temp_c");
    expect(parsed.rejectedColumns.join(" ")).toContain("Ambient Temp (C)");
    expect(parsed.rejectedColumns.join(" ")).toContain("unrecognised channel name");
  });
});
