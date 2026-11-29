// Parsing, samples and error wording for the /runs page. Sums, seals and verdicts come from the
// run-registry service. Nothing is computed or graded here.
export type BudgetForm = { runId: string; refId: string; delta: string; terms: string };
export type SealForm = {
  runId: string; createdAt: string; tire: string; logged: string; tol: string; achieved: string;
  track: string; car: string; setup: string; models: string; result: string; provenance: string;
};
export type BudgetTerm = { subsystem: string; delta_s: number; change?: string; sensitivity_id?: string };
export type BudgetResult = { ok: boolean; run_id: string; reference_run_id: string; delta_s: number; terms: BudgetTerm[]; conservation_check_s: number; tolerance_s: number };
export type SealResult = { ok: boolean; record: Record<string, unknown>; sha256: string; export_allowed_as_result: boolean; note: string | null };

export const EMPTY_BUDGET: BudgetForm = { runId: "", refId: "", delta: "", terms: "" };
export const EMPTY_SEAL: SealForm = {
  runId: "", createdAt: "", tire: "", logged: "", tol: "", achieved: "",
  track: "{}", car: "{}", setup: "{}", models: "{}", result: "{}", provenance: "",
};

// Made-up numbers, only to show the screen.
export const SAMPLE_BUDGET: BudgetForm = {
  runId: "sample-run-B", refId: "sample-run-A", delta: "-0.250",
  terms: ["Aero | -0.120 | rear wing +1 step | sens-sample-1", "Mechanical grip | -0.090 | softer rear ARB | sens-sample-2", "Tyre | -0.040 | pressure -0.5 psi | sens-sample-3"].join("\n"),
};
export const SAMPLE_SEAL: SealForm = {
  runId: "sample-run-B", createdAt: "2026-01-01T00:00:00Z", tire: "illustrative sample, not a tyre test", logged: "", tol: "", achieved: "",
  track: '{"name":"sample track"}', car: '{"name":"sample car"}', setup: '{"note":"sample"}', models: '{"lap":"sample"}', result: '{"lap_time_s":91.0}', provenance: "made-up sample entry",
};

const lines = (s: string) => s.split("\n").map((l) => l.trim()).filter(Boolean);
const num = (label: string, s: string): number => {
  const v = Number(s);
  if (s.trim() === "" || !Number.isFinite(v)) throw new Error(`${label} must be a number.`);
  return v;
};

export function parseBudget(f: BudgetForm) {
  if (!f.runId.trim() || !f.refId.trim()) throw new Error("Both the run id and the reference run id are needed.");
  const terms = lines(f.terms).map((l, i) => {
    const c = l.split("|").map((x) => x.trim());
    if (c.length < 2) throw new Error(`Term line ${i + 1} needs: subsystem | lap time change s | change | sensitivity id.`);
    return { subsystem: c[0], delta_s: num(`Term line ${i + 1} lap time change`, c[1]), change: c[2] ?? "", ...(c[3] ? { sensitivity_id: c[3] } : {}) };
  });
  if (terms.length === 0) throw new Error("Add at least one term.");
  return { run_id: f.runId.trim(), reference_run_id: f.refId.trim(), delta_s: num("Lap time delta", f.delta), terms };
}

const obj = (label: string, s: string): Record<string, unknown> => {
  let v: unknown;
  try { v = JSON.parse(s || "{}"); } catch { throw new Error(`${label} is not valid JSON.`); }
  if (typeof v !== "object" || v === null || Array.isArray(v)) throw new Error(`${label} must be a JSON object.`);
  return v as Record<string, unknown>;
};

export function parseSeal(f: SealForm) {
  if (!f.runId.trim() || !f.createdAt.trim()) throw new Error("Run id and created-at are needed.");
  const wantsCorr = [f.logged, f.tol, f.achieved].some((x) => x.trim() !== "");
  return {
    run_id: f.runId.trim(), created_at: f.createdAt.trim(),
    track: obj("Track", f.track), car: obj("Car", f.car), setup: obj("Setup", f.setup),
    models: obj("Models", f.models), result: obj("Result", f.result),
    tire_data_source: f.tire.trim() || null,
    correlation: wantsCorr ? { logged_lap_id: f.logged.trim(), tolerance_s: num("Tolerance", f.tol), achieved_s: num("Achieved difference", f.achieved) } : null,
    provenance: lines(f.provenance),
  };
}

// The API wraps a service refusal as `API 422 ...: {json}`. Turn the known codes into plain words.
export function explainRunError(message: string): string {
  const i = message.indexOf("{");
  if (i >= 0) {
    try {
      const body = JSON.parse(message.slice(i));
      const d = body.detail ?? body;
      if (d.error === "ORPHAN_TERMS") return `Not sealed: every term must cite a sensitivity id. Missing on: ${(d.terms_without_id ?? []).join(", ")}.`;
      if (d.error === "CONSERVATION_FAILED") return `The terms do not add up to the lap delta. ${d.detail ?? ""} Fix the numbers, nothing was adjusted for you.`;
      if (d.error === "NO_TIRE_DATA_SOURCE") return "A run cannot be sealed without a tyre data source label.";
    } catch { /* fall through */ }
  }
  return message.replace(/^API \d+ [^:]*:\s*/, "").slice(0, 300) || "The request failed.";
}
