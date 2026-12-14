/**
 * lib/tornadoRun.ts
 *
 * The client half of the tornado's submit-then-poll contract.
 *
 * `POST /api/v1/sensitivity` used to answer with the chart, holding one request open
 * for thirteen quarter-car solves (23.7 s measured). Anything in front of the API that
 * gives up sooner (the studio's rewrite hop answers 500 text/plain at 30 s) cut the
 * request, the solver finished into nothing, the page showed an error, and the trial
 * run had already been spent.
 *
 * The route answers 202 with a run id now, and the id is the client's key: presenting
 * it again joins the run that already exists, whether it is still solving or already
 * finished. So the retry after a dropped connection costs neither a second solve nor a
 * second run, and the page keeps the id in sessionStorage so a reload resumes instead
 * of paying twice.
 */

export type TornadoFetcher = (path: string, init?: RequestInit) => Promise<Response>;

export interface TornadoResult {
  base_kpis: Record<string, number>;
  kpi_labels: Record<string, string>;
  sensitivities: Array<{
    param_key: string;
    param_label: string;
    sensitivity: Record<string, number | null>;
    magnitude: number | null;
    status?: string;
    unavailable_deltas_pct?: number[];
  }>;
  perturbation_pct: number;
  n_simulations: number;
  n_perturbations_not_computed?: number;
}

export interface TornadoView {
  run_id: string;
  status: "queued" | "running" | "completed" | "failed";
  payload?: TornadoResult;
  error?: string;
  error_kind?: string;
  attempt?: number;
  note?: string;
}

/** A failure the page can show as written, with what the API said if it said anything. */
export class TornadoRunError extends Error {
  readonly kind: "transport" | "api" | "no_run_id" | "timeout";
  readonly status: number;
  readonly apiDetail: string | null;

  constructor(args: {
    kind: "transport" | "api" | "no_run_id" | "timeout";
    status: number;
    apiDetail?: string | null;
    message: string;
  }) {
    super(args.message);
    this.name = "TornadoRunError";
    this.kind = args.kind;
    this.status = args.status;
    this.apiDetail = args.apiDetail ?? null;
  }
}

/** The sessionStorage key a run id is remembered under, per payload. */
export function runKey(payload: unknown): string {
  return `sl.tornado.run:${JSON.stringify(payload ?? null)}`;
}

export function rememberRun(payload: unknown, runId: string): void {
  try {
    sessionStorage.setItem(runKey(payload), runId);
  } catch {
    // A browser that refuses storage still works: it just cannot resume after a reload.
  }
}

export function forgetRun(payload: unknown): void {
  try {
    sessionStorage.removeItem(runKey(payload));
  } catch {
    /* ignore */
  }
}

export function recallRun(payload: unknown): string | null {
  try {
    return sessionStorage.getItem(runKey(payload));
  } catch {
    return null;
  }
}

const POLL_INTERVAL_MS = 1500;
const POLL_DEADLINE_MS = 5 * 60 * 1000;

async function readJson(res: Response): Promise<any> {
  try {
    return await res.json();
  } catch {
    return null;
  }
}

/**
 * Submit the sweep (or rejoin the run this payload already opened) and poll until it
 * answers.
 *
 * `onPhase` is told "submitted", "polling" and, when the API restarted a run the
 * infrastructure killed, "retrying" with the API's own note: that is the customer's
 * business, not ours to keep quiet.
 */
export async function runTornado(
  fetcher: TornadoFetcher,
  payload: object,
  opts: {
    authHeader: () => Record<string, string>;
    runId?: string | null;
    onPhase?: (phase: "submitted" | "polling" | "retrying", detail?: string) => void;
    now?: () => number;
    sleep?: (ms: number) => Promise<void>;
  },
): Promise<{ result: TornadoResult; runId: string }> {
  const now = opts.now ?? (() => Date.now());
  const sleep = opts.sleep ?? ((ms: number) => new Promise<void>((r) => setTimeout(r, ms)));
  const startedAt = now();

  let res: Response;
  try {
    res = await fetcher("/api/v1/sensitivity", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...opts.authHeader(),
        ...(opts.runId ? { "X-Run-Id": opts.runId } : {}),
      },
      body: JSON.stringify(payload),
    });
  } catch (e) {
    const why = e instanceof Error && e.message ? e.message : "no detail";
    throw new TornadoRunError({
      kind: "transport",
      status: 0,
      message:
        `The request to the API failed before any answer came back (${why}). ` +
        "Nothing from this sweep reached the page.",
    });
  }

  // The compatibility path: a caller that asked for async_run: false gets the chart.
  if (res.status === 200) {
    const body = await readJson(res);
    const runId = res.headers?.get?.("X-Run-Id") ?? "";
    if (body && typeof body === "object" && "sensitivities" in body) {
      if (runId) forgetRun(payload);
      return { result: body as TornadoResult, runId };
    }
    throw new TornadoRunError({
      kind: "api",
      status: res.status,
      message: "The API answered 200 with something that is not a sensitivity chart.",
    });
  }

  if (res.status !== 202) {
    const body = await readJson(res);
    const detail =
      (body && typeof body === "object" && (body.detail ?? body.message)) || null;
    const asText = typeof detail === "string" ? detail : detail ? JSON.stringify(detail) : null;
    throw new TornadoRunError({
      kind: "api",
      status: res.status,
      apiDetail: asText,
      message: asText
        ? `The API refused this sweep (HTTP ${res.status}): ${asText}`
        : `The API refused this sweep with HTTP ${res.status} and no detail.`,
    });
  }

  const accepted = await readJson(res);
  const runId: string | undefined = accepted?.run_id ?? res.headers?.get?.("X-Run-Id") ?? undefined;
  if (!runId) {
    throw new TornadoRunError({
      kind: "no_run_id",
      status: 202,
      message:
        "The API accepted this sweep but the response carried no run id, so the page cannot follow it.",
    });
  }
  rememberRun(payload, runId);
  opts.onPhase?.("submitted", runId);

  for (;;) {
    await sleep(POLL_INTERVAL_MS);
    opts.onPhase?.("polling", runId);
    let poll: Response;
    try {
      poll = await fetcher(`/api/v1/sensitivity/runs/${encodeURIComponent(runId)}`, {
        method: "GET",
        headers: { ...opts.authHeader() },
      });
    } catch {
      // One dropped poll says nothing about the run; the next one will tell.
      if (now() - startedAt > POLL_DEADLINE_MS) throw deadline(startedAt, runId);
      continue;
    }
    if (poll.status === 404) {
      forgetRun(payload);
      throw new TornadoRunError({
        kind: "api",
        status: 404,
        message: `The API has no record of run ${runId}, so the page cannot follow it. Nothing from this sweep was kept.`,
      });
    }
    if (poll.ok) {
      const view = (await readJson(poll)) as TornadoView | null;
      if (view?.note) opts.onPhase?.("retrying", view.note);
      if (view?.status === "failed") {
        forgetRun(payload);
        throw new TornadoRunError({
          kind: "api",
          status: 200,
          apiDetail: view.error ?? null,
          message: view.error
            ? `This sweep did not produce an answer: ${view.error}`
            : "This sweep failed and the API did not say why.",
        });
      }
      if (view?.status === "completed" && view.payload) {
        forgetRun(payload);
        return { result: view.payload, runId };
      }
    }
    if (now() - startedAt > POLL_DEADLINE_MS) throw deadline(startedAt, runId);
  }
}

function deadline(startedAt: number, runId: string): TornadoRunError {
  const seconds = Math.round((Date.now() - startedAt) / 1000);
  return new TornadoRunError({
    kind: "timeout",
    status: 0,
    message:
      `This sweep was still running after ${seconds} s, so the page stopped waiting. ` +
      `Run ${runId} is still on the API: press Run to pick it up again, and nothing extra is charged.`,
  });
}
