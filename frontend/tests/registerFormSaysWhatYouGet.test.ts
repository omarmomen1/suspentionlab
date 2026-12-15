/**
 * The sign-up form says what a new account gets, and says so before anyone has to ask.
 *
 * The audit of f20b46d1 found the form never mentioned the seven-day trial or the fifty runs.
 * Both numbers are the server's own defaults - DEFAULT_TRIAL_DAYS and DEFAULT_SIMULATION_LIMIT
 * in src/suspensionlab/backend/services/trial_service.py - so the sentence can be checked
 * against the thing that enforces it rather than against a marketing page.
 */
import { describe, it, expect, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import fs from "node:fs";
import path from "node:path";

(globalThis as any).React = React;

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => "/auth/register",
}));
vi.mock("next/link", () => ({
  default: ({ href, children, prefetch: _p, ...props }: any) => React.createElement("a", { href, ...props }, children),
}));
vi.mock("../contexts/AuthContext", () => ({
  useAuth: () => ({ register: vi.fn(async () => undefined) }),
}));

const root = path.resolve(import.meta.dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(root, rel), "utf8");

describe("the sign-up form", () => {
  it("says the trial length and the run allowance, before anyone signs up", async () => {
    const { default: RegisterPage } = await import("../app/auth/register/page");
    const html = renderToStaticMarkup(React.createElement(RegisterPage));
    const text = html.replace(/<[^>]*>/g, " ");
    expect(text).toContain("7-day trial");
    expect(text).toContain("50 solver runs");
  });

  it("marks the account as created before it navigates away", () => {
    const src = read("app/auth/register/page.tsx");
    const success = src.indexOf("await register(");
    const created = src.indexOf("setCreated(true);", success);
    const push = src.indexOf('router.push("/onboarding")', success);
    expect(created, "the page never records that the account was created").toBeGreaterThan(-1);
    expect(push, "the page never navigates to onboarding").toBeGreaterThan(-1);
    expect(created).toBeLessThan(push);
    // And the form cannot be submitted twice while it is leaving.
    expect(src).toContain("disabled={loading || created}");
  });
});
