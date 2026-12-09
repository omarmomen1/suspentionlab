import { describe, it, expect } from "vitest";
import { submitWithClientRunId } from "../hooks/useQuarterCarSimulation";

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("submitWithClientRunId", () => {
  it("asks again with the same client run id when the answer is a 5xx, and adopts that job", async () => {
    const seen: string[] = [];
    let call = 0;
    const post = async (id: string) => {
      seen.push(id);
      call += 1;
      return call === 1
        ? jsonResponse(504, { detail: "Simulation exceeded its time ceiling." })
        : jsonResponse(202, { job_id: "job-1", status: "PENDING" });
    };

    const res = await submitWithClientRunId(post, () => "run-abc");

    expect(seen).toEqual(["run-abc", "run-abc"]);
    expect(res.status).toBe(202);
    expect((await res.json()).job_id).toBe("job-1");
  });

  it("asks again on a 408, which is also a lost answer", async () => {
    const seen: string[] = [];
    let call = 0;
    const post = async (id: string) => {
      seen.push(id);
      call += 1;
      return call === 1
        ? jsonResponse(408, { detail: "timeout" })
        : jsonResponse(200, { job_id: "job-2", status: "COMPLETED" });
    };

    const res = await submitWithClientRunId(post, () => "run-def");

    expect(seen).toEqual(["run-def", "run-def"]);
    expect(res.status).toBe(200);
  });

  it("does not ask again when the answer is a refusal the server meant", async () => {
    const seen: string[] = [];
    const post = async (id: string) => {
      seen.push(id);
      return jsonResponse(402, { detail: "Monthly simulation quota reached." });
    };

    const res = await submitWithClientRunId(post, () => "run-ghi");

    expect(seen).toHaveLength(1);
    expect(res.status).toBe(402);
  });
});
