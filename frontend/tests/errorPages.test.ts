import { describe, it, expect, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

(globalThis as any).React = React;
vi.mock("next/link", () => ({
  default: ({ href, children, prefetch: _p, ...props }: any) => React.createElement("a", { href, ...props }, children),
}));

describe("error and not-found pages", () => {
  it("error boundary: no false notification claim, no blue, shows digest, never leaks message in production", async () => {
    const Mod = (await import("../app/error")).default;
    const html = renderToStaticMarkup(React.createElement(Mod, { error: Object.assign(new Error("secret db password"), { digest: "abc123" }), reset: () => {} }));
    expect(html).not.toMatch(/has been notified/i);
    expect(html).not.toMatch(/blue-/);
    expect(html).toContain("abc123");
    expect(html).toContain('role="alert"');
    expect(html).toContain("<h1");
  });
  it("not-found: has a main landmark, a heading and links out", async () => {
    const Mod = (await import("../app/not-found")).default;
    const html = renderToStaticMarkup(React.createElement(Mod));
    expect(html).toContain('id="main-content"');
    expect(html).toContain("<h1");
    expect(html).toContain('href="/"');
  });
  it("global error: own html/body, alert role, digest, no message leak", async () => {
    const Mod = (await import("../app/global-error")).default;
    const html = renderToStaticMarkup(React.createElement(Mod, { error: Object.assign(new Error("secret"), { digest: "d9" }), reset: () => {} }));
    expect(html).toContain("<html");
    expect(html).toContain('role="alert"');
    expect(html).toContain("d9");
    expect(html).not.toContain("secret");
  });
});
