/**
 * GET /health - what is this studio serving?
 *
 * Answers, from the customer-facing origin: this build's commit and build time
 * (baked at build time by scripts/write-build-info.mjs), when this process
 * started, which backend the /api rewrite points at, and that backend's own
 * build block when it answers.
 *
 * Cheap and solver-free: no physics import, at most one short cached request to
 * the backend every 30s. Public (PUBLIC_ROUTES in middleware.ts) so an outside
 * check does not need a session cookie.
 *
 * 200 = the artefact knows its own commit. 503 = it does not: a real gap that
 * must not read as healthy.
 */
import { NextResponse } from "next/server";
import { healthPayload } from "../../lib/health";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET() {
  const payload = await healthPayload();
  return NextResponse.json(payload, {
    status: payload.identity_ok ? 200 : 503,
    headers: { "cache-control": "no-store" },
  });
}
