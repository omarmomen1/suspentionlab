import { describe, expect, it } from "vitest";
import { createRunGate, runHandlingAnalysis } from "../lib/handlingRun";

function deferred<T>() {
  let resolve!: (v: T) => void;
  const promise = new Promise<T>((r) => (resolve = r));
  return { promise, resolve };
}

// A screen that records what the page state would hold, plus a way to hold each call's solves.
function harness() {
  const gate = createRunGate();
  const screen: any = { running: false, diagram: null, scenario: null, comparison: null, solved: 0, errors: 0, runningWrites: [] as boolean[] };
  const held: Record<string, { diagram: any; scenario: any; compare: any }> = {};
  const calls: Record<string, string[]> = {};
  const start = (car: string) => {
    held[car] = { diagram: deferred(), scenario: deferred(), compare: deferred() };
    calls[car] = [];
    return runHandlingAnalysis<string>({
      gate,
      params: car,
      api: {
        diagram: (p) => { calls[p].push("diagram"); return held[p].diagram.promise; },
        scenario: (p) => { calls[p].push("scenario"); return held[p].scenario.promise; },
        compare: (p) => { calls[p].push("compare"); return held[p].compare.promise; },
      },
      set: {
        running: (v) => { screen.running = v; screen.runningWrites.push(v); },
        diagram: (v) => (screen.diagram = v),
        validity: () => {},
        provenance: () => {},
        warnings: () => {},
        scenario: (v) => (screen.scenario = v),
        comparison: (v) => (screen.comparison = v),
      },
      onSolved: () => { screen.solved += 1; },
      onError: () => { screen.errors += 1; },
    });
  };
  const flush = () => new Promise((r) => setTimeout(r, 0));
  const finishAll = async (car: string) => {
    held[car].diagram.resolve({ diagram: `diagram:${car}` });
    await flush();
    held[car].scenario.resolve(`scenario:${car}`);
    await flush();
    held[car].compare.resolve(`comparison:${car}`);
    await flush();
  };
  return { screen, held, calls, start, finishAll, flush };
}

describe("handling analysis: the newest call wins", () => {
  it("older call finishing last does not overwrite the newer car, and running stays true until the newest finishes", async () => {
    const h = harness();
    const first = h.start("default-1200kg");
    const second = h.start("workspace-1320kg");

    // The newest call finishes first. The screen is its result and the flag clears.
    await h.finishAll("workspace-1320kg");
    expect(h.screen.diagram).toBe("diagram:workspace-1320kg");
    expect(h.screen.scenario).toBe("scenario:workspace-1320kg");
    expect(h.screen.comparison).toBe("comparison:workspace-1320kg");
    expect(h.screen.running).toBe(false);

    // The older call now finishes. Nothing on screen changes.
    await h.finishAll("default-1200kg");
    await Promise.all([first, second]);
    expect(h.screen.diagram).toBe("diagram:workspace-1320kg");
    expect(h.screen.scenario).toBe("scenario:workspace-1320kg");
    expect(h.screen.comparison).toBe("comparison:workspace-1320kg");
    expect(h.screen.solved).toBe(1);
    expect(h.screen.running).toBe(false);
  });

  it("the older call finishing first does not clear running while the newest is in flight", async () => {
    const h = harness();
    h.start("default-1200kg");
    h.start("workspace-1320kg");
    await h.finishAll("default-1200kg");
    expect(h.screen.running).toBe(true);
    expect(h.screen.diagram).toBeNull();
    expect(h.screen.scenario).toBeNull();
    expect(h.screen.solved).toBe(0);
    await h.finishAll("workspace-1320kg");
    expect(h.screen.running).toBe(false);
    expect(h.screen.diagram).toBe("diagram:workspace-1320kg");
    expect(h.screen.solved).toBe(1);
  });

  it("diagram and scenario never come from different runs, and an overtaken call stops asking", async () => {
    const h = harness();
    h.start("default-1200kg");
    h.held["default-1200kg"].diagram.resolve({ diagram: "diagram:default-1200kg" });
    await h.flush();
    expect(h.screen.diagram).toBe("diagram:default-1200kg");
    h.start("workspace-1320kg");
    h.held["default-1200kg"].scenario.resolve("scenario:default-1200kg");
    await h.flush();
    // Overtaken: its scenario is dropped and it never requests the comparison.
    expect(h.screen.scenario).toBeNull();
    expect(h.calls["default-1200kg"]).toEqual(["diagram", "scenario"]);
    await h.finishAll("workspace-1320kg");
    expect(h.screen.diagram).toBe("diagram:workspace-1320kg");
    expect(h.screen.scenario).toBe("scenario:workspace-1320kg");
  });

  it("an error from an overtaken call is not shown", async () => {
    const gate = createRunGate();
    const errors: any[] = [];
    const noop = () => {};
    const mk = (fail: boolean) =>
      runHandlingAnalysis<string>({
        gate, params: "p",
        api: {
          diagram: () => (fail ? Promise.reject(new Error("boom")) : Promise.resolve({ diagram: "d" })),
          scenario: () => Promise.resolve("s"),
          compare: () => Promise.resolve("c"),
        },
        set: { running: noop, diagram: noop, validity: noop, provenance: noop, warnings: noop, scenario: noop, comparison: noop },
        onSolved: noop,
        onError: (e) => errors.push(e),
      });
    const a = mk(true);
    const b = mk(false);
    await Promise.all([a, b]);
    expect(errors).toEqual([]);
  });
});
