import { describe, expect, it } from "vitest";
import {
  assumptionNoticeLines,
  createRunGate,
  runHandlingAnalysis,
  warningsToShow,
} from "../lib/handlingRun";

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

  it("draws no chip for a notice that names no figure and carries an empty unit", () => {
    // An ignored input has no figure to name, so the server sends assumed_value null and
    // unit "". The row must read as the server's sentence, with no empty chip before it.
    const lines = assumptionNoticeLines([
      {
        code: "IGNORED_INPUT",
        message: "K_arb_r was sent but this model has no rear bar: it was ignored.",
        assumed_value: null,
        unit: "",
        affects: ["points"],
        assumed_values: null,
      },
    ]);

    expect(lines).toEqual([
      { figure: "", message: "K_arb_r was sent but this model has no rear bar: it was ignored." },
    ]);
  });

  it("still shows a notice that names no figure", () => {
    const lines = assumptionNoticeLines([{ message: "Roll center heights defaulted." }]);

    expect(lines).toEqual([{ figure: "", message: "Roll center heights defaulted." }]);
  });

  it("shows every figure when one notice covers more than one, in the server's order", () => {
    const lines = assumptionNoticeLines([
      {
        code: "ROLL_CENTER_DEFAULTED",
        message: "Roll center heights were not supplied: both heights assumed.",
        assumed_value: 0.05,
        unit: "m",
        assumed_values: { front: 0.05, rear: 0.06 },
      },
    ]);

    // The chip must not say 0.05 m while the sentence names two figures.
    expect(lines).toEqual([
      { figure: "0.05 m front / 0.06 m rear", message: "Roll center heights were not supplied: both heights assumed." },
    ]);
  });

  it("uses the single value when the server names no per-place figures", () => {
    expect(
      assumptionNoticeLines([{ message: "A.", assumed_value: 30000, unit: "N/m", assumed_values: null }]),
    ).toEqual([{ figure: "30,000 N/m", message: "A." }]);
    expect(
      assumptionNoticeLines([{ message: "A.", assumed_value: 30000, unit: "N/m", assumed_values: {} }]),
    ).toEqual([{ figure: "30,000 N/m", message: "A." }]);
  });

  it("drops a per-place figure that is not a number instead of printing a blank one", () => {
    expect(
      assumptionNoticeLines([
        { message: "A.", assumed_value: 0.05, unit: "m", assumed_values: { front: 0.05, rear: "unknown" } },
      ]),
    ).toEqual([{ figure: "0.05 m front", message: "A." }]);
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

describe("warningsToShow", () => {
  const notice = { figure: "0.05 m front / 0.06 m rear", message: "Roll center heights defaulted." };

  it("drops the whole warnings list when the server sent structured notices", () => {
    // The two lists are the same assumptions written twice. A warning whose text happens
    // to differ from every notice is still the same assumption, so it goes too.
    expect(warningsToShow(["Roll center heights defaulted.", "Aero C_l defaulted."], [notice])).toEqual([]);
  });

  it("keeps a repeated assumption rather than matching on text", () => {
    // Two identical sentences in the warnings list are two real warnings until a notice
    // says otherwise; a text match would silently delete one of them.
    expect(warningsToShow(["Aero C_l defaulted.", "Aero C_l defaulted."], [])).toEqual([
      "Aero C_l defaulted.",
      "Aero C_l defaulted.",
    ]);
  });

  it("shows every warning when the server sends no notices at all", () => {
    expect(warningsToShow(["Roll center heights defaulted."], [])).toEqual(["Roll center heights defaulted."]);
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
