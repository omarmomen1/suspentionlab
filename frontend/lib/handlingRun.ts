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
    scenario(params: P): Promise<any>;
    compare(params: P): Promise<any>;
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
  onSolved(diagramRes: any): void;
  onError(err: any): void;
}

export async function runHandlingAnalysis<P>(d: HandlingRunDeps<P>): Promise<void> {
  const id = d.gate.begin();
  d.set.running(true);
  try {
    const diagRes = await d.api.diagram(d.params);
    if (!d.gate.isLatest(id)) return;
    d.set.diagram(diagRes.diagram);
    d.set.validity(diagRes.validity);
    d.set.provenance(diagRes.provenance);
    d.set.warnings(Array.isArray(diagRes.assumptions_warnings) ? diagRes.assumptions_warnings : []);

    const scenRes = await d.api.scenario(d.params);
    if (!d.gate.isLatest(id)) return;
    d.set.scenario(scenRes);

    const compRes = await d.api.compare(d.params);
    if (!d.gate.isLatest(id)) return;
    d.set.comparison(compRes);

    d.onSolved(diagRes);
  } catch (err: any) {
    if (d.gate.isLatest(id)) d.onError(err);
  } finally {
    if (d.gate.isLatest(id)) d.set.running(false);
  }
}
