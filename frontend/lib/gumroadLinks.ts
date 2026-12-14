/**
 * Purchase links fail closed.
 *
 * A checkout link is only rendered when the product it resolves to is one the API
 * can honour for that button. The authority is the server's own table,
 * KNOWN_GUMROAD_PRODUCTS in src/suspensionlab/backend/api/routes/gumroad_routes.py:
 * an id or permalink that table does not know is refused by the purchase endpoint,
 * so a link pointing at one takes the buyer's money and hands back an error.
 *
 * Membership in the table is not enough, which is the part that bit us. The table
 * also knows the Race Team & FSAE Pass (10 seats, one purchase carries ten seats
 * whatever the quantity says). The team button on this site sells Team Pass per
 * seat, so a link that resolves to the ten-seat product is a mis-sell even though
 * the table knows it: one purchase would hand out ten seats for one seat's price.
 * So each kind of button names the shape of product it may sell, and anything else
 * falls back to /pricing.
 *
 * NEXT_PUBLIC_* is inlined at build time, so whatever Render holds is what ships.
 * This module is what makes that safe: an empty, stale, renamed or plain wrong
 * value degrades to an extra click on /pricing, never to a wrong sale.
 *
 * The mirror below is checked against the server table by
 * tests/gumroadPurchaseLinks.test.ts. Adding a product on the server without adding
 * it here turns that test red, which is the point: the next stale listing should be
 * a failing test rather than a customer complaint.
 */

/**
 * The Pro listing as it is published today.
 *
 * Used when NEXT_PUBLIC_GUMROAD_PRO_URL is not set on the build. It goes through
 * `resolvePurchaseLink` like any configured URL, so it can only ever sell a product
 * this button is allowed to sell - the permalink is in KNOWN_GUMROAD_PRODUCTS below.
 *
 * This exists because the Pro card used to fall through to a mailto to
 * enterprise@suspensionlab.pro when the variable was missing, and suspensionlab.pro
 * returns NXDOMAIN on A, MX and NS: the most popular tier had no way to buy it and a
 * dead link where the button should have been.
 */
export const PUBLISHED_PRO_CHECKOUT_URL = "https://gumroad.com/l/suspensionlab-pro";

/** Where every button that cannot be trusted to sell goes instead. */
export const PRICING_PATH = "/pricing";

export type PurchaseKind = "pro" | "team";

export interface KnownGumroadProduct {
  productId: string;
  plan: "PRO" | "ENTERPRISE";
  name: string;
  /** Slugs that identify this product: the /l/ permalink a buyer sees. */
  permalinks: readonly string[];
  /** Fixed-seat product: one purchase carries this many seats whatever the quantity says. */
  seatsPerPurchase: number | null;
}

/**
 * Mirror of the server's KNOWN_GUMROAD_PRODUCTS. Every id and permalink was read
 * from the live store, never inferred.
 */
export const KNOWN_GUMROAD_PRODUCTS: readonly KnownGumroadProduct[] = [
  {
    productId: "n7Fkrczdx5j7Q7qFeY2irQ==",
    plan: "PRO",
    name: "SuspensionLab Studio - Pro Engineer Pass",
    permalinks: ["suspensionlab-pro", "geryu"],
    seatsPerPurchase: null,
  },
  {
    productId: "kp5RZMFTS1F9vKa3wbEtVg==",
    plan: "ENTERPRISE",
    name: "SuspensionLab Studio - Team Pass",
    permalinks: ["suspensionlab-team-pass", "atrcrg"],
    seatsPerPurchase: null,
  },
  {
    productId: "mq3mROfA_H8Ivwux9gYzLg==",
    plan: "ENTERPRISE",
    name: "SuspensionLab Studio - Race Team & FSAE Pass (10 Seats)",
    permalinks: ["suspensionlab-team", "bvyew"],
    seatsPerPurchase: 10,
  },
  {
    // The earlier Pro listing: $50, published before the 79-dollar Pro Engineer Pass
    // and still on sale. It issues Pro keys, so a Pro button pointed at it is allowed.
    productId: "x-z05JyRsxJ_druSGL6fRQ==",
    plan: "PRO",
    name: "SuspensionLab Studio - Pro Engineer Pass (earlier listing, still on sale at $50)",
    permalinks: ["sltma"],
    seatsPerPurchase: null,
  },
];

/** The shape of product each button is allowed to sell. */
const SELLS: Record<PurchaseKind, { plan: KnownGumroadProduct["plan"]; fixedSeats: boolean }> = {
  // Pro is sold per seat, one seat per purchase.
  pro: { plan: "PRO", fixedSeats: false },
  // Team Pass is sold per seat, one seat per purchase, quantity on the checkout is
  // the seat count. The ten-seat fixed bundle is a different product at a different
  // price and is refused here.
  team: { plan: "ENTERPRISE", fixedSeats: false },
};

/** Gumroad storefronts only. A permalink that looks like ours on another host is not ours. */
function isGumroadHost(hostname: string): boolean {
  const host = hostname.toLowerCase();
  return host === "gumroad.com" || host.endsWith(".gumroad.com");
}

/** Reduce a checkout URL to the bare permalink slug, or null if it is not one. */
function permalinkOf(rawUrl: string): string | null {
  let parsed: URL;
  try {
    parsed = new URL(rawUrl);
  } catch {
    return null;
  }
  if (parsed.protocol !== "https:") return null;
  if (!isGumroadHost(parsed.hostname)) return null;
  const segments = parsed.pathname.split("/").filter((segment) => segment.length > 0);
  if (segments.length === 0) return null;
  // /l/<permalink> is the buyer-facing form; /<seller>/<permalink> is the other one.
  const slug = segments[0].toLowerCase() === "l" ? segments[1] : segments[segments.length - 1];
  if (!slug) return null;
  return decodeURIComponent(slug).trim().toLowerCase();
}

/** The table entry a checkout URL resolves to, or null. */
export function productForCheckoutUrl(rawUrl: string | null | undefined): KnownGumroadProduct | null {
  const trimmed = (rawUrl ?? "").trim();
  if (!trimmed) return null;
  const slug = permalinkOf(trimmed);
  if (!slug) return null;
  for (const product of KNOWN_GUMROAD_PRODUCTS) {
    if (product.permalinks.includes(slug)) return product;
  }
  return null;
}

/** True when this product is one the given button is allowed to sell. */
export function isSellableFor(kind: PurchaseKind, product: KnownGumroadProduct): boolean {
  const sells = SELLS[kind];
  if (product.plan !== sells.plan) return false;
  const isFixedSeat = product.seatsPerPurchase !== null;
  return isFixedSeat === sells.fixedSeats;
}

/**
 * The href a purchase button renders: the configured URL when it resolves to a
 * product this button may sell, otherwise /pricing.
 */
export function resolvePurchaseLink(kind: PurchaseKind, rawUrl: string | null | undefined): string {
  const product = productForCheckoutUrl(rawUrl);
  if (!product || !isSellableFor(kind, product)) return PRICING_PATH;
  return (rawUrl ?? "").trim();
}
