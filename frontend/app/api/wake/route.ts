/**
 * GET /api/wake — is the solver service answering yet?
 *
 * The waking state needs one cheap, same-origin question it can ask every few
 * seconds while the API boots. This route answers it from the studio's own
 * process: one short request to the API's /health, bounded by
 * WAKE_PROBE_TIMEOUT_MS, and no solver import anywhere on the path.
 *
 * Why not ask the API from the browser: the browser's own calls go through the
 * /api rewrite, which is exactly the hop that hangs during a cold start. A
 * same-origin probe is answered by the studio, which is already up (it served
 * this page), so the visitor gets an answer in about two seconds instead of
 * waiting for a hung request to fail.
 *
 * 200 always. The body carries the state; a 5xx here would itself look like the
 * fault this route exists to rule out.
 */
import { NextResponse } from "next/server";
import generated from "../../../lib/build-info.generated.json";
import { resolveBackendOrigin } from "../../../lib/build-info";
import { probeWake } from "../../../lib/wake";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET() {
  const origin = resolveBackendOrigin(generated, process.env.BACKEND_URL);
  const probe = await probeWake(origin);

  return NextResponse.json(
    {
      state: probe.state,
      backend_origin: origin,
      http_status: probe.httpStatus,
      answered_ms: probe.answeredMs,
      detail: probe.detail,
      checked_at: new Date().toISOString().replace(/\.\d{3}Z$/, "Z"),
    },
    { status: 200, headers: { "cache-control": "no-store" } },
  );
}
