/**
 * lib/handlingRun.ts
 *
 * One full /handling analysis, with a latest-call-wins gate.
 *
 * The page starts a solve on mount with its default car, then starts another about 300 ms
 * later once the workspace vehicle has been copied in. Before this gate both calls wrote
 * the screen as they finished, so the older car could land last, the diagram and the
 * scenario could come from different runs, and the first call to finish cleared the
 * "solving" flag while the other was still in flight.
 *
 * Now only the newest call may write any state or clear the flag. An older call that is
 * overtaken stops at its next checkpoint and does not issue its remaining requests.
 *
 * One action, one charge. A full analysis is three requests, and the trial used to be
 * charged for each of them. The diagram call opens the run and the server names it in
 * `run_id`; the scenario and the comparison carry that id back so they are served as
 * part of the same run instead of drawing the counter down again. The id is handed to
 * `onRunId` as well, so the page can keep any further call of the same action (the
 * bar-step card, a sweep) on the same run.
 */

export interface RunGate {
  begin(): number;
  isLatest(id: number): boolean;
}

export function createRunGate(): RunGate {
  let latest = 0;
  return {
    begin: () => ++latest,
    isLatest: (id) => id === latest,
  };
}

/** One server assumption notice, as the /handling notice box shows it. */
export interface AssumptionNoticeLine {
  /** The assumed figure the server named, e.g. "18000 N/m". Empty when it named none. */
  figure: string;
  /** The server's own sentence. The page does not author this text. */
  message: string;
}

/**
 * A unit the server uses for a dimensionless quantity is not a unit.
 *
 * The handling route marks a coefficient with "1"; other routes in this app mark one with "-"
 * (see unitText in app/experiment and app/compare). Printing either beside the number gives a
 * chip that reads like a typo - "0.1 1" - and a notice whose figure looks like a mistake is a
 * notice the reader stops trusting. Both markers are dropped, so a dimensionless figure is the
 * bare number, which is what it is.
 */
function unitText(raw: unknown): string {
  if (typeof raw !== "string") return "";
  const text = raw.trim();
  return text === "" || text === "-" || text === "1" ? "" : text;
}

/**
 * Read the server's structured assumption notices into lines for the notice box.
 *
 * The sentence is the server's, unchanged. The assumed figure is kept beside it rather
 * than folded in, so the number that was assumed is on screen even when the sentence
 * leaves it implicit. Where one notice covers more than one figure the server names them
 * in `assumed_values` (the roll centre notice carries front and rear), and every one of
 * them is shown, in the server's order, instead of the single `assumed_value` standing in
 * for the pair. A notice that carries neither is dropped instead of leaving a blank.
 */
export function assumptionNoticeLines(raw: unknown): AssumptionNoticeLine[] {
  if (!Array.isArray(raw)) return [];
  const lines: AssumptionNoticeLine[] = [];
  for (const item of raw) {
    if (!item || typeof item !== "object") continue;
    const notice = item as {
      message?: unknown;
      assumed_value?: unknown;
      unit?: unknown;
      assumed_values?: unknown;
    };
    const message = typeof notice.message === "string" ? notice.message.trim() : "";
    const value =
      typeof notice.assumed_value === "number" && Number.isFinite(notice.assumed_value)
        ? notice.assumed_value
        : null;
    const unit = unitText(notice.unit);
    const named =
      notice.assumed_values && typeof notice.assumed_values === "object" && !Array.isArray(notice.assumed_values)
        ? Object.entries(notice.assumed_values as Record<string, unknown>).filter(
            (entry): entry is [string, number] =>
              typeof entry[1] === "number" && Number.isFinite(entry[1] as number),
          )
        : [];
    const withUnit = (n: number) => `${n.toLocaleString("en-US")}${unit ? ` ${unit}` : ""}`;
    const figure = named.length
      ? named.map(([where, n]) => `${withUnit(n)} ${where}`).join(" / ")
      : value === null
        ? ""
        : withUnit(value);
    if (message || figure) lines.push({ figure, message });
  }
  return lines;
}

/**
 * The sentences to show when the server sent no structured notices.
 *
 * The server sends the same assumptions twice: a list of sentences in
 * `assumptions_warnings` and the same sentences as objects in `assumption_notices`. The
 * structured field is the one with the figure attached, so it is shown when it is there
 * and the warnings list is dropped whole.
 *
 * Dropping by text match was the first attempt and it is the wrong rule: two equal
 * strings are a coincidence of dual-writing, so a page that leans on the match will
 * quietly delete a real repeated assumption the day one arrives. Presence of the field
 * is the honest test.
 */
export function warningsToShow(warnings: string[], notices: AssumptionNoticeLine[]): string[] {
  return notices.length ? [] : warnings;
}

export interface HandlingRunDeps<P> {
  gate: RunGate;
  params: P;
  api: {
    diagram(params: P): Promise<any>;
    scenario(params: P, runId?: string | null): Promise<any>;
    compare(params: P, runId?: string | null): Promise<any>;
  };
  set: {
    running(v: boolean): void;
    diagram(v: any): void;
    validity(v: any): void;
    provenance(v: any): void;
    warnings(v: string[]): void;
    /** The server's structured assumption notices, one line each. */
    notices?(lines: AssumptionNoticeLine[]): void;
    scenario(v: any): void;
    comparison(v: any): void;
  };
  /** The run the server opened for this action, as soon as the diagram answers. */
  onRunId?(runId: string | null): void;
  onSolved(diagramRes: any): void;
  onError(err: any): void;
}

export async function runHandlingAnalysis<P>(d: HandlingRunDeps<P>): Promise<void> {
  const id = d.gate.begin();
  d.set.running(true);
  try {
    const diagRes = await d.api.diagram(d.params);
    // The server charges the run it opens here. Every later call of this action joins
    // it, so the customer pays once for the press that started it.
    const runId = (diagRes && diagRes.run_id) || null;
    d.onRunId?.(runId);
    if (!d.gate.isLatest(id)) return;
    d.set.diagram(diagRes.diagram);
    d.set.validity(diagRes.validity);
    d.set.provenance(diagRes.provenance);
    const notices = assumptionNoticeLines(diagRes.assumption_notices);
    const warnings = Array.isArray(diagRes.assumptions_warnings) ? diagRes.assumptions_warnings : [];
    d.set.warnings(warningsToShow(warnings, notices));
    d.set.notices?.(notices);

    const scenRes = await d.api.scenario(d.params, runId);
    if (!d.gate.isLatest(id)) return;
    d.set.scenario(scenRes);

    const compRes = await d.api.compare(d.params, runId);
    if (!d.gate.isLatest(id)) return;
    d.set.comparison(compRes);

    d.onSolved(diagRes);
  } catch (err: any) {
    if (d.gate.isLatest(id)) d.onError(err);
  } finally {
    if (d.gate.isLatest(id)) d.set.running(false);
  }
}
