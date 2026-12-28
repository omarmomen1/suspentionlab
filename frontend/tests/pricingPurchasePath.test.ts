/**
 * The Pro card sells, and the fallback it sells through is checked like any other link.
 *
 * The card used to render a mailto to enterprise@suspensionlab.pro when
 * NEXT_PUBLIC_GUMROAD_PRO_URL was not set on the build. suspensionlab.pro returns NXDOMAIN on
 * A, MX and NS (checked at dns.google on 15 Dec 2026, with gumroad.com as the control), so the
 * most popular tier had no working purchase path at all.
 *
 * The published listing is now the fallback. It is not trusted for being a constant: it goes
 * through the same table and the same per-button rules as a configured URL, so if the listing
 * ever stops being a sellable Pro product this test goes red instead of the button going dead.
 */
import { describe, it, expect, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import fs from "node:fs";
import path from "node:path";

import {
  PRICING_PATH,
  PUBLISHED_PRO_CHECKOUT_URL,
  isSellableFor,
  productForCheckoutUrl,
  resolvePurchaseLink,
} from "../lib/gumroadLinks";

(globalThis as any).React = React;

const user = { user_id: "u-1", email: "driver@example.com", plan: "FREE" };

vi.mock("../contexts/AuthContext", () => ({
  useAuth: () => ({ user }),
}));

const root = path.resolve(import.meta.dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(root, rel), "utf8");

describe("the Pro card has a purchase path that exists", () => {
  it("falls back to a listing the purchase table knows and the Pro button may sell", () => {
    const product = productForCheckoutUrl(PUBLISHED_PRO_CHECKOUT_URL);
    expect(product, "the published Pro listing is not in KNOWN_GUMROAD_PRODUCTS").not.toBeNull();
    expect(isSellableFor("pro", product!)).toBe(true);
    expect(resolvePurchaseLink("pro", PUBLISHED_PRO_CHECKOUT_URL)).toBe(PUBLISHED_PRO_CHECKOUT_URL);
  });

  it("still refuses a listing nobody added, even as the fallback", () => {
    expect(resolvePurchaseLink("pro", "https://gumroad.com/l/a-listing-nobody-added")).toBe(PRICING_PATH);
  });

  it("renders the buy control when no Pro URL is configured", async () => {
    const before = process.env.NEXT_PUBLIC_GUMROAD_PRO_URL;
    delete process.env.NEXT_PUBLIC_GUMROAD_PRO_URL;
    try {
      const { default: PricingPage } = await import("../app/pricing/page");
      const html = renderToStaticMarkup(React.createElement(PricingPage));
      expect(html).toContain("Buy on Gumroad ($79)");
      expect(html).toContain(`href="${PUBLISHED_PRO_CHECKOUT_URL}"`);
      expect(html).toContain('target="_blank"');
      expect(html).not.toContain("mailto:enterprise@suspensionlab.pro");
    } finally {
      if (before === undefined) delete process.env.NEXT_PUBLIC_GUMROAD_PRO_URL;
      else process.env.NEXT_PUBLIC_GUMROAD_PRO_URL = before;
    }
  });

  it("does not send anyone to the address on a domain that does not resolve", () => {
    const page = read("app/pricing/page.tsx");
    expect(page).not.toContain("mailto:enterprise@suspensionlab.pro");
  });
});
