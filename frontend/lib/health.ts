/**
 * Shared payload for /health and /ready.
 *
 * Build identity comes from the build-time record; the backend block is one
 * short, cached request to the origin the /api rewrite points at. No solver
 * import anywhere on this path.
 */
import generated from "./build-info.generated.json";
import { buildIdentityBody, identityStatus, resolveBackendOrigin } from "./build-info";

export const BACKEND_TIMEOUT_MS = 1500;
export const BACKEND_CACHE_MS = 30_000;

export type BackendIdentity = {
  origin: string;
  reachable: boolean;
  commit: string | null;
  build_time: string | null;
  native_core_loaded: boolean | null;
  error?: string;
};

let cache: { at: number; value: BackendIdentity } | null = null;

export async function probeBackend(origin: string): Promise<BackendIdentity> {
  if (!origin) {
    return { origin: "", reachable: false, commit: null, build_time: null, native_core_loaded: null, error: "no backend origin configured" };
  }
  try {
    // eslint-disable-next-line no-restricted-syntax -- server-side probe of the
    // backend's own /health on an absolute origin; apiFetch() would rewrite it
    // through NEXT_PUBLIC_API_URL and attach user credentials this must not carry.
    const res = await fetch(`${origin}/health`, {
      signal: AbortSignal.timeout(BACKEND_TIMEOUT_MS),
      cache: "no-store",
      headers: { accept: "application/json" },
    });
    if (!res.ok) {
      return { origin, reachable: false, commit: null, build_time: null, native_core_loaded: null, error: `backend /health returned ${res.status}` };
    }
    const payload = (await res.json()) as { build?: { commit?: string; build_time?: string; native_core_loaded?: boolean } };
    const build = payload?.build;
    return {
      origin,
      reachable: true,
      commit: build?.commit ?? null,
      build_time: build?.build_time ?? null,
      native_core_loaded: build?.native_core_loaded ?? null,
    };
  } catch (error) {
    const message =
      error instanceof Error
        ? error.name === "TimeoutError"
          ? "backend /health timed out"
          : error.message
        : "backend /health failed";
    return { origin, reachable: false, commit: null, build_time: null, native_core_loaded: null, error: message };
  }
}

export async function backendIdentity(origin: string): Promise<BackendIdentity> {
  const now = Date.now();
  if (cache && cache.value.origin === origin && now - cache.at < BACKEND_CACHE_MS) return cache.value;
  const value = await probeBackend(origin);
  cache = { at: now, value };
  return value;
}

export async function healthPayload() {
  const runtimeBackendUrl = process.env.BACKEND_URL;
  const origin = resolveBackendOrigin(generated, runtimeBackendUrl);
  const identity = buildIdentityBody(generated, {
    nowMs: Date.now(),
    uptimeSeconds: process.uptime(),
    runtimeBackendUrl,
  });
  const backend = await backendIdentity(origin);
  return {
    ...identity,
    backend,
    checked_at: new Date().toISOString().replace(/\.\d{3}Z$/, "Z"),
    identity_ok: identityStatus(generated) === "ok",
    backend_origin: origin,
  };
}
