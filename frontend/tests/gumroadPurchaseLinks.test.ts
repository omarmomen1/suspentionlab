import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";
import {
  KNOWN_GUMROAD_PRODUCTS,
  PRICING_PATH,
  resolvePurchaseLink,
  productForCheckoutUrl,
} from "../lib/gumroadLinks";

const FRONTEND_ROOT = path.resolve(import.meta.dirname, "..");
const REPO_ROOT = path.resolve(FRONTEND_ROOT, "..");
const SERVER_TABLE_PATH = path.join(
  REPO_ROOT,
  "src",
  "suspensionlab",
  "backend",
  "api",
  "routes",
  "gumroad_routes.py"
);

interface ServerProduct {
  productId: string;
  plan: string;
  name: string;
  permalinks: string[];
  seatsPerPurchase: number | null;
}

/** Read KNOWN_GUMROAD_PRODUCTS out of the server module, so the mirror can be checked. */
function readServerTable(): ServerProduct[] {
  const source = fs.readFileSync(SERVER_TABLE_PATH, "utf-8");
  const start = source.indexOf("KNOWN_GUMROAD_PRODUCTS: tuple[KnownGumroadProduct, ...] = (");
  expect(start).toBeGreaterThan(-1);
  const end = source.indexOf("\n)", start);
  expect(end).toBeGreaterThan(start);
  const block = source.slice(start, end);
  const entries = block.split("KnownGumroadProduct(").slice(1);
  return entries.map((entry) => {
    const productId = /product_id="([^"]+)"/.exec(entry)?.[1];
    const plan = /plan=PlanTier\.([A-Z]+)/.exec(entry)?.[1];
    const name = /name="([^"]+)"/.exec(entry)?.[1];
    const permalinkBlock = /permalinks=\(([^)]*)\)/.exec(entry)?.[1] ?? "";
    const permalinks = [...permalinkBlock.matchAll(/"([^"]+)"/g)].map((match) => match[1]);
    const seats = /seats_per_purchase=(\d+)/.exec(entry)?.[1];
    return {
      productId: productId ?? "",
      plan: plan ?? "",
      name: name ?? "",
      permalinks,
      seatsPerPurchase: seats === undefined ? null : Number(seats),
    };
  });
}

describe("Gumroad purchase links fail closed", () => {
  it("sends a missing pro link to /pricing instead of guessing a store URL", () => {
    expect(resolvePurchaseLink("pro", undefined)).toBe(PRICING_PATH);
    expect(resolvePurchaseLink("pro", "")).toBe(PRICING_PATH);
    expect(resolvePurchaseLink("pro", "   ")).toBe(PRICING_PATH);
  });

  it("allows the per-seat Pro product the server can honour", () => {
    const url = "https://suspendlab.gumroad.com/l/suspensionlab-pro";
    expect(resolvePurchaseLink("pro", url)).toBe(url);
    expect(resolvePurchaseLink("pro", "https://gumroad.com/l/suspensionlab-pro?wanted=true")).toBe(
      "https://gumroad.com/l/suspensionlab-pro?wanted=true"
    );
  });

  it("refuses the team button a fixed-seat product, because one purchase would sell ten seats for one seat's price", () => {
    // The table knows this product: it is the Race Team & FSAE Pass, ten seats per
    // purchase at $499. The team button sells Team Pass per seat, so knowing it is
    // not the same as being allowed to sell it.
    expect(productForCheckoutUrl("https://suspendlab.gumroad.com/l/suspensionlab-team")?.seatsPerPurchase).toBe(10);
    expect(resolvePurchaseLink("team", "https://suspendlab.gumroad.com/l/suspensionlab-team")).toBe(PRICING_PATH);
    expect(resolvePurchaseLink("team", "https://suspendlab.gumroad.com/l/bvyew")).toBe(PRICING_PATH);
  });

  it("allows the team button the per-seat Team Pass the pricing page sells", () => {
    const url = "https://suspendlab.gumroad.com/l/suspensionlab-team-pass";
    expect(resolvePurchaseLink("team", url)).toBe(url);
  });

  it("allows the pro button the earlier Pro listing that still sells keys", () => {
    // The second Pro product in the store: a published listing that issues Pro keys.
    // A buyer who pays for it must get Pro, so a Pro button may point at it.
    expect(resolvePurchaseLink("pro", "https://suspendlab.gumroad.com/l/sltma")).toBe(
      "https://suspendlab.gumroad.com/l/sltma"
    );
  });

  it("refuses a pro button pointed at a team product", () => {
    expect(resolvePurchaseLink("pro", "https://suspendlab.gumroad.com/l/suspensionlab-team-pass")).toBe(PRICING_PATH);
  });

  it("refuses a permalink the server table does not know", () => {
    // A listing published in the store but absent from KNOWN_GUMROAD_PRODUCTS takes
    // the money and answers 400, so it must never be linked.
    expect(resolvePurchaseLink("pro", "https://suspendlab.gumroad.com/l/a-new-listing-nobody-added")).toBe(PRICING_PATH);
  });

  it("refuses a product id, which is not a purchase link", () => {
    expect(resolvePurchaseLink("pro", "n7Fkrczdx5j7Q7qFeY2irQ==")).toBe(PRICING_PATH);
  });

  it("refuses a permalink that only looks like ours on a host we do not control", () => {
    expect(resolvePurchaseLink("pro", "https://gumroad.com.evil.test/l/suspensionlab-pro")).toBe(PRICING_PATH);
    expect(resolvePurchaseLink("pro", "https://evilgumroad.com/l/suspensionlab-pro")).toBe(PRICING_PATH);
    expect(resolvePurchaseLink("pro", "http://gumroad.com/l/suspensionlab-pro")).toBe(PRICING_PATH);
  });

  it("keeps the frontend allowlist equal to the server table it mirrors", () => {
    const server = readServerTable();
    expect(server.length).toBeGreaterThan(0);
    expect(
      KNOWN_GUMROAD_PRODUCTS.map((product) => ({
        productId: product.productId,
        plan: product.plan,
        name: product.name,
        permalinks: [...product.permalinks],
        seatsPerPurchase: product.seatsPerPurchase,
      }))
    ).toEqual(server);
  });

  it("renders no purchase link on a page that has not asked the resolver", () => {
    const pages = [
      path.join("app", "settings", "page.tsx"),
      path.join("app", "pricing", "page.tsx"),
      path.join("components", "PlanGate.tsx"),
    ];
    for (const page of pages) {
      const source = fs.readFileSync(path.join(FRONTEND_ROOT, page), "utf-8");
      expect(source).toContain("resolvePurchaseLink(");
      expect(source).not.toMatch(/gumroad\.com\/l\//);
    }
  });
});
