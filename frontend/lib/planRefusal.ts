/**
 * Reading a plan refusal out of an API error.
 *
 * The API answers a plan refusal with an RFC 7807 body whose detail says which plan the feature
 * needs, and answers an expired evaluation with a trial-limit body (limit_type TRIAL_EXPIRED).
 * Both are plan states, not failures: a page should show its plan gate for either, and must never
 * print the payload at the reader.
 */

export type PlanRefusal = {
  plan: "PRO" | "ENTERPRISE";
  reason: "plan" | "trial_expired";
};

const TRIAL_EXPIRED = /TRIAL_EXPIRED|evaluation period has expired|Your trial has expired/i;
const NAMED_PLAN = /requires the (PRO|ENTERPRISE) plan/i;

/**
 * @param raw the joined error text from the page's loaders
 * @param routePlan the plan this route itself requires, used when a trial-limit body names none
 */
export function planRefusal(raw: string, routePlan: "PRO" | "ENTERPRISE"): PlanRefusal | null {
  const named = raw.match(NAMED_PLAN)?.[1]?.toUpperCase() as "PRO" | "ENTERPRISE" | undefined;
  if (TRIAL_EXPIRED.test(raw)) return { plan: named ?? routePlan, reason: "trial_expired" };
  return named ? { plan: named, reason: "plan" } : null;
}

/**
 * The detail sentence out of an RFC 7807 body, with the payload dropped. A page may print this;
 * it may not print the body.
 */
export function humanError(raw: string): string {
  return raw
    .split(" | ")
    .map((part) => {
      const detail = part.match(/"detail"\s*:\s*"([^"]+)"/)?.[1];
      const head = part.split(":")[0]?.trim();
      const body = (detail ?? "")
        .replace(/\s*Upgrade at \/pricing to unlock it\.?/i, "")
        .trim();
      if (body) return head ? `${head}: ${body}` : body;
      return part.replace(/\s*:\s*\{[\s\S]*$/, "").trim() || "request failed";
    })
    .join(" · ");
}
