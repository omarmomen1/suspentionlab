import { describe, expect, it } from "vitest";
import { LapRunError, runLap14 } from "../lib/v2/lap14";
import { stageForLapPhase } from "../lib/solveProgress";

/**
 * A run the API restarted after its own server died.
 *
 * The API answers a poll with a note and the attempt number when it had to
 * restart a run the infrastructure killed. The page used to have no way to show
 * that: the phase callback carried no note, so a customer watching the spinner
 * could not tell a normal two-minute lap from a run that had already died once.
 * These tests pin the sentence through to the page, and pin the failed message
 * that replaces "the solver's result was lost with the process and nothing was
 * kept".
 */

function json(body: unknown, status: number): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

const RETRY_NOTE =
  "Our server restarted while this run was solving. It is being retried automatically " +
  "(attempt 2 of 2) and nothing extra is counted against your quota.";

const LOST_RUN =
  "Our server restarted while this run was solving and the result was lost. " +
  "That was our fault, not your inputs, and this run was not counted against your quota. " +
  "Press Run Solver to run it again.";

describe("a restarted run", () => {
  it("tells the page it is being retried, in the API's own words", async () => {
    const responses = [
      json({ run_id: "run-1", status: "queued" }, 202),
      json({ run_id: "run-1", status: "queued", note: RETRY_NOTE, attempt: 2 }, 200),
      json({ run_id: "run-1", status: "completed", payload: { total_time_s: 41.2 } }, 200),
    ];
    let i = 0;
    const fetcher = async () => responses[Math.min(i++, responses.length - 1)];
    const phases: string[] = [];
    const notes: (string | undefined)[] = [];

    const out = await runLap14(
      fetcher as never,
      { solver_mode: "DYNAMIC_TRANSIENT_14DOF" },
      (phase, note) => {
        phases.push(phase);
        notes.push(note);
      },
    );

    expect(out.total_time_s).toBe(41.2);
    expect(phases).toContain("retrying");
    expect(notes).toContain(RETRY_NOTE);
    // The stage stays "job": the solver is running on the server either way.
    expect(stageForLapPhase("retrying")).toBe("job");
  }, 20000);

  it("shows what happened and what was done about it when the run could not be saved", async () => {
    const responses = [
      json({ run_id: "run-2", status: "queued" }, 202),
      json({ run_id: "run-2", status: "failed", error: LOST_RUN, error_kind: "instance_stopped" }, 200),
    ];
    let i = 0;
    const fetcher = async () => responses[Math.min(i++, responses.length - 1)];

    let failure: LapRunError | null = null;
    try {
      await runLap14(fetcher as never, { solver_mode: "DYNAMIC_TRANSIENT_14DOF" });
    } catch (e) {
      failure = e as LapRunError;
    }

    expect(failure).not.toBeNull();
    expect(failure!.message).toContain("not your inputs");
    expect(failure!.message).toContain("not counted against your quota");
    expect(failure!.message).not.toContain("nothing was kept");
    expect(failure!.message.toLowerCase()).not.toContain("solver failed");
  }, 20000);
});
