/**
 * Shared payload for /health and /ready.
 *
 * Build identity comes from the build-time record; the backend block is one
 * short, cached request to the origin the /api rewrite points at. No solver
 * import anywhere on this path.
 *
 * The probe has to outlast a cold boot. A free Render instance that has been
 * idle answers HTTP 503 from its own hibernation page (header
 * `x-render-routing: hibernate-pending-wake`) while it wakes, and the API
 * container boots in ~13 s and answers ~14 s after that (measured 2026-12-09
 * 05:38Z). A 1500 ms budget could never see that instance up, so it reported
 * every wake as an unreachable backend.
 */
import generated from "./build-info.generated.json";
import { buildIdentityBody, identityStatus, resolveBackendOrigin } from "./build-info";
import { RENDER_HIBERNATE_HEADER, isRenderWake } from "./serviceStatus";

/**
 * How long a probe waits for the backend before it gives up, sized to a cold
 * wake rather than to a warm answer.
 *
 * Measured wakes: ~13-14 s on 2026-12-09 05:38Z, and 20.9 s on 2026-12-10
 * 05:06Z, when a 20 s budget expired a second before the container answered and
 * /ready called a waking service unreachable. A cold start got slower between
 * the two measurements, which is what made the old number silently wrong, so
 * this one is set at more than twice the slowest measurement and carries the
 * date it was taken. If a wake is measured slower than 22 s, raise this again
 * rather than leaving it to time out. Only used by /health and /ready, which are
 * cheap and solver-free.
 */
export const BACKEND_TIMEOUT_MS = 45_000;
export const BACKEND_CACHE_MS = 30_000;
/** A failed probe is re-taken quickly: a wake or a recovery must be visible in seconds. */
export const BACKEND_NEGATIVE_CACHE_MS = 5_000;

export type BackendIdentity = {
  origin: string;
  reachable: boolean;
  /**
   * True when the backend is asleep rather than broken: Render's hibernation page
   * answered, or the probe ran out of time inside the cold-wake window without an
   * answer. A waking backend is not a failing one.
   */
  waking: boolean;
  commit: string | null;
  build_time: string | null;
  native_core_loaded: boolean | null;
  error?: string;
};

let cache: { at: number; value: BackendIdentity } | null = null;

export async function probeBackend(origin: string): Promise<BackendIdentity> {
  if (!origin) {
    return { origin: "", reachable: false, waking: false, commit: null, build_time: null, native_core_loaded: null, error: "no backend origin configured" };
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
      const waking = isRenderWake(res.status, res.headers.get(RENDER_HIBERNATE_HEADER));
      return {
        origin,
        reachable: false,
        waking,
        commit: null,
        build_time: null,
        native_core_loaded: null,
        error: waking
          ? "backend asleep (Render hibernate-pending-wake)"
          : `backend /health returned ${res.status}`,
      };
    }
    const payload = (await res.json()) as { build?: { commit?: string; build_time?: string; native_core_loaded?: boolean } };
    const build = payload?.build;
    return {
      origin,
      reachable: true,
      waking: false,
      commit: build?.commit ?? null,
      build_time: build?.build_time ?? null,
      native_core_loaded: build?.native_core_loaded ?? null,
    };
  } catch (error) {
    // A probe that ran out of time inside the cold-wake window has not learned
    // that the backend is broken: it has learned that the backend did not answer
    // yet. Render's hibernation page is one way to be asleep; a slow boot with no
    // page at all is the other, and it used to be reported as unreachable.
    const timedOut = error instanceof Error && (error.name === "TimeoutError" || error.name === "AbortError");
    if (timedOut) {
      return {
        origin,
        reachable: false,
        waking: true,
        commit: null,
        build_time: null,
        native_core_loaded: null,
        error: `backend still starting: no answer within ${BACKEND_TIMEOUT_MS} ms`,
      };
    }
    const message = error instanceof Error ? error.message : "backend /health failed";
    return { origin, reachable: false, waking: false, commit: null, build_time: null, native_core_loaded: null, error: message };
  }
}

export async function backendIdentity(origin: string): Promise<BackendIdentity> {
  const now = Date.now();
  if (cache && cache.value.origin === origin) {
    const ttl = cache.value.reachable ? BACKEND_CACHE_MS : BACKEND_NEGATIVE_CACHE_MS;
    if (now - cache.at < ttl) return cache.value;
  }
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
