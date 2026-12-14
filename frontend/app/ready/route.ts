/**
 * GET /ready - can this studio serve a request end to end?
 *
 * Ready means: this artefact knows its own commit, and the backend its /api
 * rewrite points at answers /health. 503 when either is false, so a deploy check
 * or an uptime monitor fails on it instead of reading a 200 that means nothing.
 *
 * The 503 contract does not change, but the payload says which 503 this is. A
 * free Render instance that has been idle answers 503 from its own hibernation
 * page while it wakes (`x-render-routing: hibernate-pending-wake`), and a wake
 * that answers no page at all still boots in 13-21 s; either way that is a nap,
 * not an outage, and `waking: true` names it so a monitor can hold instead of
 * paging. `backend.error` carries the reason either way.
 *
 * Same facts as /health plus `ready`. Cheap and solver-free.
 */
import { NextResponse } from "next/server";
import { healthPayload } from "../../lib/health";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET() {
  const payload = await healthPayload();
  const ready = payload.identity_ok && payload.backend.reachable;
  return NextResponse.json(
    { ...payload, ready, waking: payload.backend.waking },
    { status: ready ? 200 : 503, headers: { "cache-control": "no-store" } },
  );
}
