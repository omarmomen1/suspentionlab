import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { DERIVED_RH_FL, DERIVED_VERT_G, derivedChannelList, isDerivedChannel } from "../lib/correlationDerivedChannels";

const page = readFileSync(path.resolve(process.cwd(), "app/correlation/page.tsx"), "utf8");
// The CSV parser lives in lib/telemetryCsv.ts so it can be tested on the body it posts.
const parser = readFileSync(path.resolve(process.cwd(), "lib/telemetryCsv.ts"), "utf8");

describe("derived correlation inputs are labelled", () => {
  it("says the derived vert_g is not an accelerometer reading", () => {
    expect(DERIVED_VERT_G).toMatch(/damper_fl/);
    expect(DERIVED_VERT_G).toMatch(/not an accelerometer reading/);
    expect(DERIVED_RH_FL).toMatch(/not a ride-height reading/);
  });

  it("flags only the derived channels", () => {
    const d = { vert_g: DERIVED_VERT_G };
    expect(isDerivedChannel("vert_g", d)).toBe(true);
    expect(isDerivedChannel("rh_fl", d)).toBe(false);
    expect(isDerivedChannel(undefined, d)).toBe(false);
    expect(isDerivedChannel("vert_g", {})).toBe(false);
    expect(derivedChannelList({}).length).toBe(0);
    expect(derivedChannelList(d)).toEqual([{ key: "vert_g", note: DERIVED_VERT_G }]);
  });

  it("the parser records the derivation where it happens and the page shows it", () => {
    expect(parser).toMatch(/derivedChannels\["vert_g"\] = DERIVED_VERT_G/);
    expect(parser).toMatch(/derivedChannels\["rh_fl"\] = DERIVED_RH_FL/);
    expect(page).toContain("correlation-derived-channels");
    expect(page).toContain("correlation-derived-active");
  });

  it("the derivation itself is unchanged", () => {
    expect(parser).toContain("((d[i + 1] - 2 * d[i] + d[i - 1]) / 1000.0) / (dt * dt)");
    expect(parser).toContain("Math.max(-4, Math.min(4,");
  });
});
