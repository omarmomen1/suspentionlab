/**
 * The pricing page must not claim a billing period the app does not enforce.
 *
 * The Pro card said "$79 / month" and the FAQ said "($79/month)". Nothing in the Gumroad
 * routes enforces an expiry, so the checkout behind the card is a one-off purchase and
 * "monthly" was a term the code could not back. The price stays; the word goes.
 *
 * This is the honest direction of the fix: the alternative - writing an expiry so the word
 * becomes true - would be a commercial change dressed as a copy correction.
 */
import { describe, it, expect } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import fs from "node:fs";
import path from "node:path";

(globalThis as any).React = React;

const root = path.resolve(import.meta.dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(root, rel), "utf8");

describe("the pricing page", () => {
  it("does not describe the Pro price as monthly", () => {
    const src = read("app/pricing/page.tsx");
    expect(src).not.toContain('billing: "/ month"');
    expect(src).not.toContain("$79/month");
    expect(src).not.toContain("$79 per month");
  });

  it("still sells Pro at $79", () => {
    const src = read("app/pricing/page.tsx");
    expect(src).toContain('price: "$79"');
    expect(src).toContain("Pro Engineer ($79) unlocks");
  });

  it("keeps the Team Pass year, which is a term the product does state", () => {
    expect(read("app/pricing/page.tsx")).toContain("per seat / year");
  });
});
