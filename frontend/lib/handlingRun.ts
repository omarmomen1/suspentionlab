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
    d.set.warnings(Array.isArray(diagRes.assumptions_warnings) ? diagRes.assumptions_warnings : []);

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
