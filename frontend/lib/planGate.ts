export const PLAN_LEVELS: Record<string, number> = {
  FREE: 0,
  PRO: 1,
  TRIAL: 1,
  // The top tier. It is sold as Team Pass and stored as ENTERPRISE, because that is the
  // key existing licence keys and existing accounts carry; TEAM is the same tier. Two
  // keys, one tier, one name a customer ever sees: see PLAN_DISPLAY_NAMES.
  TEAM: 2,
  ENTERPRISE: 2,
};

/**
 * The name of each stored plan key where a customer reads it.
 *
 * Three tiers are sold: Starter (free), Pro Engineer ($79/month) and Team Pass ($499 per
 * seat per year). A stored key is not a product name: showing "ENTERPRISE" to someone who
 * bought a Team Pass tells them they are on a plan the pricing page does not sell.
 */
export const PLAN_DISPLAY_NAMES: Record<string, string> = {
  FREE: "Starter",
  PRO: "Pro Engineer",
  TRIAL: "Trial",
  TEAM: "Team Pass",
  ENTERPRISE: "Team Pass",
};

export function planDisplayName(plan?: string | null): string {
  const key = (plan ?? "FREE").toUpperCase();
  return PLAN_DISPLAY_NAMES[key] ?? key;
}

export interface PlanGateUser {
  plan?: string | null;
  email?: string | null;
  is_trial?: boolean;
  trial_status?: string | null;
  trial_expires_at?: string | null;
}

/**
 * Returns true if the user is on a trial whose status is EXPIRED or whose
 * trial_expires_at timestamp is in the past (or unparseable).
 */
export function isTrialExpired(
  user: PlanGateUser | null | undefined,
  now: Date = new Date()
): boolean {
  if (!user) return false;
  if (user.plan === "TRIAL" || user.is_trial) {
    if (user.trial_status === "EXPIRED") {
      return true;
    }
    if (user.trial_expires_at) {
      const expiresAt = new Date(user.trial_expires_at);
      if (!(expiresAt > now)) {
        return true;
      }
    }
  }
  return false;
}

/**
 * Computes the effective numeric tier level for a user, dropping expired
 * trials back to FREE (0) and mapping active TRIAL users to PRO (1).
 */
export function getUserPlanLevel(
  user: PlanGateUser | null | undefined,
  now: Date = new Date()
): number {
  if (isTrialExpired(user, now)) {
    return 0;
  }
  if (user?.is_trial && (!user.plan || user.plan === "FREE")) {
    return PLAN_LEVELS.TRIAL;
  }
  return PLAN_LEVELS[user?.plan ?? "FREE"] ?? 0;
}

/**
 * Whether the entitlement answer is known.
 *
 * "loading" means the check is still running. "failed" means the check itself did not
 * come back: a 5xx, a proxy error, a dropped connection. Neither is a refusal from the
 * server, so neither may be shown to the user as "you do not have this plan".
 */
export type EntitlementState = "loading" | "ready" | "failed";

/** What a plan gate renders. */
export type GateState = "checking" | "retry" | "allowed" | "paywall";

/**
 * The one decision a plan gate is allowed to make. A paywall is only returned once the
 * server has actually answered and the answer was "not this plan"; an unresolved or
 * failed check gets a checking or retry state instead.
 */
export function gateState(
  entitlement: EntitlementState,
  user: PlanGateUser | null | undefined,
  requiredLevel: number,
  now: Date = new Date()
): GateState {
  if (entitlement === "failed") return "retry";
  if (entitlement !== "ready") return "checking";
  return getUserPlanLevel(user, now) >= requiredLevel ? "allowed" : "paywall";
}

/**
 * After this long still checking, the gate adds a calm note and a quiet sign-in link.
 * Healthy cold loads settle in 1 to 7 s, so 8 s is past the slowest healthy load. It is
 * information only: no alarm, no retry card, and the check keeps running.
 */
export const SLOW_CHECK_HINT_MS = 8000;

export function checkIsSlow(elapsedMs: number): boolean {
  return elapsedMs >= SLOW_CHECK_HINT_MS;
}
