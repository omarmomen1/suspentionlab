import { describe, it, expect, vi, afterEach } from "vitest";
import { deliverFile, FileDeliveryError } from "../lib/report/deliver";

function stubDom() {
  const link: Record<string, unknown> = { click: vi.fn(), remove: vi.fn() };
  vi.stubGlobal("document", { createElement: () => link, body: { appendChild: vi.fn() } });
  vi.stubGlobal("URL", { createObjectURL: () => "blob:report", revokeObjectURL: vi.fn() });
  return link;
}

describe("deliverFile", () => {
  afterEach(() => { vi.unstubAllGlobals(); vi.clearAllMocks(); });

  it("saves the bytes under the name and keeps the URL for the page to offer", async () => {
    const link = stubDom();
    const got = await deliverFile(new Blob(["%PDF-1.4"]), "Report.pdf");
    expect(link.download).toBe("Report.pdf");
    expect(link.click).toHaveBeenCalled();
    // The URL survives delivery: a suppressed download leaves the page with a link to the file.
    expect(got).toEqual({ fileName: "Report.pdf", url: "blob:report" });
  });

  it("says so when there is nothing to save", async () => {
    stubDom();
    await expect(deliverFile(new Blob([]), "Report.pdf")).rejects.toBeInstanceOf(FileDeliveryError);
  });

  it("says so when the browser cannot hold the file, instead of clicking nothing", async () => {
    vi.stubGlobal("document", { createElement: () => ({ click: vi.fn(), remove: vi.fn() }), body: { appendChild: vi.fn() } });
    vi.stubGlobal("URL", {});
    await expect(deliverFile(new Blob(["%PDF-1.4"]), "Report.pdf")).rejects.toThrow(/cannot hold the report as a file/);
  });
});
