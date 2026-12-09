import { describe, expect, it } from "vitest";
import { assumptionNoticeLines, createRunGate, runHandlingAnalysis } from "../lib/handlingRun";

// The /handling notice box shows the server's own sentence for each assumption. The page
// must not author that sentence, and it must not lose the assumed figure when the server
// names one: a page that says a number was assumed without saying which number is the
// thing this reader exists to prevent.

describe("assumptionNoticeLines", () => {
  it("keeps the server's sentence unchanged and puts the assumed figure beside it", () => {
    const lines = assumptionNoticeLines([
      {
        code: "wheel_rate_assumed",
        message: "The rear wheel rate was not supplied, so a figure was assumed.",
        assumed_value: 18000,
        unit: "N/m",
        affects: ["understeer_gradient"],
      },
    ]);

    expect(lines).toEqual([
      { figure: "18,000 N/m", message: "The rear wheel rate was not supplied, so a figure was assumed." },
    ]);
  });

  it("still shows a notice that names no figure", () => {
    const lines = assumptionNoticeLines([{ message: "Roll center heights defaulted." }]);

    expect(lines).toEqual([{ figure: "", message: "Roll center heights defaulted." }]);
  });

  it("shows a figure with no unit and a unit with no figure without inventing the other", () => {
    expect(assumptionNoticeLines([{ message: "A.", assumed_value: 1200 }])).toEqual([
      { figure: "1,200", message: "A." },
    ]);
    expect(assumptionNoticeLines([{ message: "B.", unit: "N/m" }])).toEqual([
      { figure: "", message: "B." },
    ]);
  });

  it("drops an entry that carries neither a sentence nor a figure", () => {
    expect(assumptionNoticeLines([{}, { message: "   " }, null, "wheel rate"])).toEqual([]);
  });

  it("reads nothing out of a payload that has no notices", () => {
    expect(assumptionNoticeLines(undefined)).toEqual([]);
    expect(assumptionNoticeLines(null)).toEqual([]);
    expect(assumptionNoticeLines({ message: "not an array" })).toEqual([]);
    expect(assumptionNoticeLines([])).toEqual([]);
  });
});

function deps(diagramPayload: any, seen: { notices: any[] }) {
  return {
    gate: createRunGate(),
    params: {},
    api: {
      diagram: async () => diagramPayload,
      scenario: async () => ({}),
      compare: async () => ({}),
    },
    set: {
      running: () => {},
      diagram: () => {},
      validity: () => {},
      provenance: () => {},
      warnings: () => {},
      notices: (lines: any) => seen.notices.push(lines),
      scenario: () => {},
      comparison: () => {},
    },
    onSolved: () => {},
    onError: () => {},
  };
}

describe("runHandlingAnalysis notices", () => {
  it("hands the server's notices to the page", async () => {
    const seen = { notices: [] as any[] };
    await runHandlingAnalysis(
      deps(
        {
          diagram: {},
          validity: {},
          provenance: {},
          assumption_notices: [{ message: "Rear wheel rate assumed.", assumed_value: 18000, unit: "N/m" }],
        },
        seen,
      ),
    );

    expect(seen.notices).toEqual([[{ figure: "18,000 N/m", message: "Rear wheel rate assumed." }]]);
  });

  it("clears the notices on a run the server sends none for, so a stale one cannot linger", async () => {
    const seen = { notices: [] as any[] };
    await runHandlingAnalysis(deps({ diagram: {}, validity: {}, provenance: {} }, seen));

    expect(seen.notices).toEqual([[]]);
  });
});
