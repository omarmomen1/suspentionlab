/**
 * GET /ready - can this studio serve a request end to end?
 *
 * Ready means: this artefact knows its own commit, and the backend its /api
 * rewrite points at answers /health. 503 when either is false, so a deploy check
 * or an uptime monitor fails on it instead of reading a 200 that means nothing.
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
    { ...payload, ready },
    { status: ready ? 200 : 503, headers: { "cache-control": "no-store" } },
  );
}
