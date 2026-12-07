/**
 * Build identity for the studio origin.
 *
 * The facts come from lib/build-info.generated.json, written at build time by
 * scripts/write-build-info.mjs. The deployed bundle has no .git, so nothing here
 * reads the working tree at runtime.
 *
 * Nothing in this module may import a solver, a route that solves, or anything
 * from the physics package: /health is a probe and has to stay cheap.
 */

export type BuildRecord = {
  service?: string;
  commit?: string;
  commit_source?: string;
  built_at?: string;
  backend_origin?: string;
};

export type BackendIdentity = {
  origin: string;
  reachable: boolean;
  commit: string | null;
  build_time: string | null;
  native_core_loaded: boolean | null;
  error?: string;
};

export const UNKNOWN = "unknown";

const SHA_RE = /^[0-9a-f]{7,64}$/i;
const ISO_SECONDS_RE = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/;

/** A commit is only a commit when it looks like one; anything else is unknown, never echoed. */
export function normaliseCommit(value: unknown): string {
  const text = typeof value === "string" ? value.trim() : "";
  return SHA_RE.test(text) ? text.toLowerCase() : UNKNOWN;
}

export function normaliseTimestamp(value: unknown): string {
  const text = typeof value === "string" ? value.trim() : "";
  return ISO_SECONDS_RE.test(text) ? text : UNKNOWN;
}

/**
 * The backend origin the /api rewrite actually points at. Build-time value wins
 * (it is what next.config baked into the rewrite); the runtime env is the fallback
 * for a build that ran without BACKEND_URL.
 */
export function resolveBackendOrigin(record: BuildRecord, runtimeEnv?: string): string {
  const raw = (record.backend_origin || runtimeEnv || "").trim().replace(/\/+$/, "");
  if (!raw) return "";
  return raw.replace(/\/api(?:\/v\d+)?$/, "");
}

/** ok only when this artefact knows the commit it was built from. */
export function identityStatus(record: BuildRecord): "ok" | "unverified" {
  return normaliseCommit(record.commit) === UNKNOWN ? "unverified" : "ok";
}

/** Process start, derived from uptime so a lazily-loaded route cannot misreport it. */
export function processStartedAt(nowMs: number, uptimeSeconds: number): string {
  const started = new Date(nowMs - Math.round(uptimeSeconds * 1000));
  return started.toISOString().replace(/\.\d{3}Z$/, "Z");
}

export function buildIdentityBody(record: BuildRecord, runtime: { nowMs: number; uptimeSeconds: number; runtimeBackendUrl?: string }) {
  const commit = normaliseCommit(record.commit);
  const status = identityStatus(record);
  return {
    status,
    service: record.service || "suspensionlab-studio",
    commit,
    commit_source: typeof record.commit_source === "string" && record.commit_source ? record.commit_source : UNKNOWN,
    built_at: normaliseTimestamp(record.built_at),
    started_at: processStartedAt(runtime.nowMs, runtime.uptimeSeconds),
    uptime_seconds: Math.round(runtime.uptimeSeconds),
    backend_origin: resolveBackendOrigin(record, runtime.runtimeBackendUrl),
    ...(status === "unverified"
      ? {
          detail:
            "This build did not record the commit it was built from. Set RENDER_GIT_COMMIT (or build with .git present) so the served artefact can prove itself.",
        }
      : {}),
  };
}
