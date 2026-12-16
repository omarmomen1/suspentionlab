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

// Everything below runs against a response captured from the real route, not a shape written
// here. The request that produced it is the page's car with the wheel rates and the unsprung
// masses omitted, which is the case the field exists for:
//   POST /api/v1/handling/diagram  {"params": {"m": 1320, "h_cg": 0.42, "tw_f": 1.62, "tw_r": 1.62}}
// The fixture is the whole response as the server sent it; the test reads the field from it.
import capturedDiagram from "./fixtures/handling-diagram-assumption-notices.json";
import { HANDLING_ASSUMPTION_NOTICE_KEYS } from "../lib/api_client";

function deps(diagramPayload: any, seen: { notices: any[]; warnings: string[][] }) {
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
      warnings: (w: string[]) => seen.warnings.push(w),
      notices: (n: any) => seen.notices.push(n),
      scenario: () => {},
      comparison: () => {},
    },
    onSolved: () => {},
    onError: () => {},
  };
}

describe("the captured response", () => {
  const notices = (capturedDiagram as any).assumption_notices as any[];

  it("carries exactly the notice keys the response type declares", () => {
    // If the server adds or renames a field, this fails until the type in api_client.ts does
    // too. That is the check the hand-written stub could not make.
    expect(notices.length).toBeGreaterThan(0);
    for (const notice of notices) {
      expect(Object.keys(notice).sort()).toEqual([...HANDLING_ASSUMPTION_NOTICE_KEYS].sort());
    }
  });

  it("gives every notice a figure that came out of the payload", () => {
    const lines = assumptionNoticeLines(notices);
    expect(lines).toHaveLength(notices.length);
    const wheelRate = lines.find((l) => l.message.includes("K_wheel_f"));
    expect(wheelRate?.figure).toBe("30,000 N/m");
    const rollCentre = lines.find((l) => l.message.includes("Roll center"));
    expect(rollCentre?.figure).toBe("0.05 m front / 0.06 m rear");
    expect(wheelRate?.message).toBe(notices.find((n) => n.code === "WHEEL_RATE_ASSUMED")!.message);
  });

  it("prints a dimensionless figure as the bare number, not the server's unit marker", () => {
    const lines = assumptionNoticeLines([
      { code: "AERO_CL_DEFAULTED", message: "Aero C_l defaulted to 0.10 (not specified in request).", assumed_value: 0.1, unit: "1" },
      { code: "AERO_CD_DEFAULTED", message: "Aero C_d defaulted to 0.30 (not specified in request).", assumed_value: 0.3, unit: "-" },
      { code: "RATE_ASSUMED", message: "A rate was assumed.", assumed_value: 2, unit: "1/s" },
    ]);
    expect(lines[0].figure).toBe("0.1");
    expect(lines[1].figure).toBe("0.3");
    expect(lines[2].figure).toBe("2 1/s");
  });

  it("hands the captured notices to the page and drops the warnings that repeat them", async () => {
    const seen = { notices: [] as any[], warnings: [] as string[][] };
    await runHandlingAnalysis(deps(capturedDiagram, seen));

    expect(seen.notices[0]).toHaveLength(notices.length);
    expect((capturedDiagram as any).assumptions_warnings).toHaveLength(notices.length);
    expect(seen.warnings).toEqual([[]]);
  });

  it("falls back to the captured warnings when the response has no notices at all", async () => {
    const withoutField: any = { ...(capturedDiagram as any) };
    delete withoutField.assumption_notices;
    const seen = { notices: [] as any[], warnings: [] as string[][] };
    await runHandlingAnalysis(deps(withoutField, seen));

    expect(seen.notices).toEqual([[]]);
    expect(seen.warnings[0]).toEqual((capturedDiagram as any).assumptions_warnings);
  });

  it("shows the tyre-set assumption as the server's own sentence, with no invented figure", () => {
    // The understeer gradient is derived from the model's default Magic Formula set when a request
    // carries no tyre coefficients. The server says so in a notice that names no single figure, and
    // the strip has to print that sentence rather than dropping it or attaching a number to it.
    const sentence =
      "Tyre coefficients were not supplied: the model's default Magic Formula 5.2 set was used, which is a generic set and not a measurement of this car.";
    const lines = assumptionNoticeLines([
      {
        code: "TYRE_SET_ASSUMED",
        message: sentence,
        assumed_value: null,
        unit: "",
        affects: ["ay_peak_g", "kus_linear_deg_per_g", "points", "tire_envelopes"],
      },
    ]);

    expect(lines).toEqual([{ figure: "", message: sentence }]);
  });
});
