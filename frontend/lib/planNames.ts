/**
 * lib/planNames.ts — what a plan is called on screen.
 *
 * The database has four keys (FREE, PRO, TEAM, ENTERPRISE) and three things are sold.
 * The $499-per-seat-per-year Team Pass is stored as ENTERPRISE, so a paying Team Pass
 * customer was reading "ENTERPRISE" in the account menu and on every gate badge: the
 * storage key, not the product. TEAM is a key nothing produces.
 *
 * One function answers the question, so a new key or a renamed tier is one edit and
 * every badge, menu and page agrees. It does not decide what the tiers are: that is a
 * pricing call, and if a tier is added above Team Pass it gets a case here.
 */

/** Plan keys the app stores, in ascending privilege. */
export const PLAN_KEYS = ["FREE", "PRO", "TEAM", "ENTERPRISE"] as const;

export type PlanKey = (typeof PLAN_KEYS)[number];

const NAMES: Record<PlanKey, string> = {
  FREE: "Free",
  PRO: "Pro Engineer",
  // One sold tier, two storage keys: the Team Pass is stored as ENTERPRISE.
  TEAM: "Team Pass",
  ENTERPRISE: "Team Pass",
};

/**
 * The name a person sees. An unrecognised key comes back as itself rather than being
 * dressed up as a plan that might not be theirs.
 */
export function planDisplayName(key: string | null | undefined): string {
  const upper = (key ?? "FREE").toUpperCase();
  return NAMES[upper as PlanKey] ?? upper;
}

/** Whether two plan keys are the same thing sold to the customer (TEAM is ENTERPRISE). */
export function sameSoldPlan(a: string | null | undefined, b: string | null | undefined): boolean {
  return planDisplayName(a) === planDisplayName(b);
}
