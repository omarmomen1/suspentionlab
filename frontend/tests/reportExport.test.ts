import { describe, it, expect, vi, afterEach } from "vitest";

// A 200 is not a PDF, and a refused export must say why: both halves are asserted here.
vi.mock("../lib/api", () => ({ apiFetch: vi.fn() }));
import { apiFetch } from "../lib/api";
import { fetchDecisionReport, ReportExportError } from "../lib/reportExport";

const pdf = (bytes = "%PDF-1.4 x") =>
  new Response(new Blob([bytes]), { status: 200, headers: { "content-type": "application/pdf" } });

describe("fetchDecisionReport", () => {
  afterEach(() => { vi.clearAllMocks(); });

  it("asks for a pdf and names the file for what arrived", async () => {
    (apiFetch as any).mockResolvedValue(pdf());
    const got = await fetchDecisionReport("RUN-1");
    const body = JSON.parse((apiFetch as any).mock.calls[0][1].body);
    expect(body).toEqual({ run_label: "RUN-1", format: "pdf" });
    expect(got.fileName).toBe("SuspensionLab-Decision-Report-RUN-1.pdf");
    expect(got.blob.size).toBeGreaterThan(0);
  });

  it("refuses a non-PDF 200 instead of saving an error page as a report", async () => {
    (apiFetch as any).mockResolvedValue(
      new Response(new Blob(["<html>Proxy error</html>"]), { status: 200, headers: { "content-type": "text/html" } }),
    );
    const err: any = await fetchDecisionReport("RUN-2").catch((e) => e);
    expect(err).toBeInstanceOf(ReportExportError);
    expect(String(err.message)).toMatch(/did not return a PDF \(it sent text\/html\)/);
    expect(String(err.message)).toMatch(/Proxy error/);
  });

  it("carries the server's own refusal text", async () => {
    (apiFetch as any).mockResolvedValue(
      new Response(JSON.stringify({ detail: "Run RUN-3 has no sealed result to report." }), {
        status: 403,
        headers: { "content-type": "application/json" },
      }),
    );
    await expect(fetchDecisionReport("RUN-3")).rejects.toThrow(/no sealed result/);
  });

  it("refuses an empty body", async () => {
    (apiFetch as any).mockResolvedValue(pdf(""));
    await expect(fetchDecisionReport("RUN-4")).rejects.toThrow(/empty report/);
  });
});
