import { describe, it, expect } from "vitest";
import { describeExperimentError } from "../app/experiment/errorMessage";

const RID = "3b8cc66c-88d5-4b50-b49f-37fba71a8283";
const api500 = new Error(
  `API 500 : {"type":"https://api.suspensionlab.com/errors/http_500","title":"Application Error","status":500,"detail":"Experiment simulation failed.","instance":"/api/v1/experiments/run","request_id":"${RID}"}`,
);

describe("describeExperimentError", () => {
  it("never shows raw JSON for a 500 and keeps the request id as the reference", () => {
    const v = describeExperimentError(api500);
    expect(v.message).not.toContain("{");
    expect(v.message).not.toContain("API 500");
    expect(v.message).toMatch(/nothing was saved/i);
    expect(v.reference).toBe(RID);
  });
  it("passes the server's own sentence through for a 4xx", () => {
    const v = describeExperimentError(new Error('API 400 : {"detail":"k_s must be positive","request_id":"r1"}'));
    expect(v.message).toBe("k_s must be positive");
    expect(v.reference).toBe("r1");
  });
  it("asks for a new sign-in on 401 and says wait on 429", () => {
    expect(describeExperimentError(new Error("API 401 : {}")).message).toMatch(/sign in/i);
    expect(describeExperimentError(new Error("API 429 : {}")).message).toMatch(/wait/i);
  });
  it("treats a non-API failure as a connection problem", () => {
    expect(describeExperimentError(new TypeError("Failed to fetch")).message).toMatch(/connection/i);
  });
  it("does not invent a reference when the body has none", () => {
    expect(describeExperimentError(new Error("API 502 : upstream")).reference).toBeUndefined();
  });
});
