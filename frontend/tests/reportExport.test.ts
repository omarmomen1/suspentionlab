import { describe, it, expect, vi, afterEach } from "vitest";

// Wave 60: the run-label report export asks for a PDF and names the file for what arrives.
vi.mock("../lib/api", () => ({ apiFetch: vi.fn() }));
import { apiFetch } from "../lib/api";
import { downloadDecisionReport } from "../lib/reportExport";

function stubDom() {
  const link: Record<string, unknown> = { click: vi.fn(), remove: vi.fn() };
  vi.stubGlobal("document", { createElement: () => link, body: { appendChild: vi.fn() } });
  vi.stubGlobal("URL", { createObjectURL: () => "blob:x", revokeObjectURL: vi.fn() });
  return link;
}

describe("downloadDecisionReport", () => {
  afterEach(() => { vi.unstubAllGlobals(); vi.clearAllMocks(); });

  it("requests format pdf and saves application/pdf as .pdf", async () => {
    const link = stubDom();
    (apiFetch as any).mockResolvedValue(
      new Response(new Blob(["%PDF-1.4 x"]), { status: 200, headers: { "content-type": "application/pdf" } }),
    );
    await downloadDecisionReport("RUN-1");
    const body = JSON.parse((apiFetch as any).mock.calls[0][1].body);
    expect(body).toEqual({ run_label: "RUN-1", format: "pdf" });
    expect(link.download).toBe("SuspensionLab-Decision-Report-RUN-1.pdf");
  });

  it("never saves a non-PDF response under a .pdf name", async () => {
    const link = stubDom();
    (apiFetch as any).mockResolvedValue(
      new Response(new Blob(["<html></html>"]), { status: 200, headers: { "content-type": "text/html" } }),
    );
    await downloadDecisionReport("RUN-2");
    expect(link.download).toBe("SuspensionLab-Decision-Report-RUN-2.html");
  });
});
