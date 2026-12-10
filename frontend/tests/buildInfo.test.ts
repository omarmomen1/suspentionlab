import { describe, expect, it } from "vitest";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

import {
  buildIdentityBody,
  identityStatus,
  normaliseCommit,
  normaliseTimestamp,
  processStartedAt,
  resolveBackendOrigin,
  UNKNOWN,
} from "../lib/build-info";
import type { BuildRecord } from "../lib/build-info";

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

describe("the deploy-proof artefact the audit lane reads", () => {
  // A static site has no /health route to ask and no server to answer 503, so the
  // deploy proof is a file: <origin>/build-info.json, written by
  // scripts/write-build-info.mjs in prebuild. These assertions are the contract the
  // audit lane depends on - a rename or a dropped field should fail here, not in
  // the lane at 2am.
  const file = join(__dirname, "..", "public", "build-info.json");

  it("exists at public/build-info.json, because that is the URL the lane curls", () => {
    expect(existsSync(file), `missing ${file} - run npm run prebuild`).toBe(true);
  });

  it("names the service, a real commit and a baked timestamp", () => {
    const record = JSON.parse(readFileSync(file, "utf-8")) as BuildRecord;
    expect(record.service).toBe("suspensionlab-studio");
    expect(normaliseTimestamp(record.built_at)).not.toBe(UNKNOWN);
    expect(normaliseCommit(record.commit)).toMatch(/^[0-9a-f]{7,64}$/);
    expect(identityStatus(record)).toBe("ok");
  });
});
