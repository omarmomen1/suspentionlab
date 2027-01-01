"use client";
import { useAuth } from "../contexts/AuthContext";
import { useEffect, useRef, useState } from "react";
import { checkIsSlow, gateState, PLAN_LEVELS, SLOW_CHECK_HINT_MS } from "../lib/planGate";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { signInHref } from "../lib/signInHref";
import { claimAccessChip, releaseAccessChip } from "../lib/compactAccessChip";
import { PRICING_PATH, resolvePurchaseLink } from "../lib/gumroadLinks";

interface PlanGateProps {
  required: "PRO" | "ENTERPRISE";
  children: React.ReactNode;
  /** If true, renders an upgrade overlay placeholder rather than replacing inline */
  overlay?: boolean;
  /** If true, renders a compact inline pill suitable for toolbars */
  compact?: boolean;
  feature?: string;
}

const PLAN_COPY = {
  PRO: {
    badge: "PRO",
    color: "text-signal border-signal/30 bg-black/30",
    desc: "Upgrade to Pro Engineer ($79/mo) to unlock full telemetry, multi-body solvers, and exports.",
  },
  ENTERPRISE: {
    // The sold name. "ENTERPRISE" is the storage key for the Team Pass, not a product
    // anyone can buy, so it never appears on a badge.
    badge: "TEAM PASS",
    color: "text-signal border-signal/30 bg-black/30",
    // What the Team Pass adds, not what it repeats. Everything Pro Engineer includes is
    // included here too - TEAM_PASS is the ENTERPRISE tier, one level above PRO in
    // PLAN_LEVELS (backend/security/auth.py:27-33) - so listing Pro's own capabilities
    // back at a Pro buyer tells them they are missing something they already pay for.
    desc: "Team Pass ($499 per seat/yr) adds seats and a shared workspace on top of everything in Pro Engineer.",
  },
};

const PRO_DELIVERABLES = [
  {
    code: "01",
    title: "7-DOF Full-Car & Bicycle Solvers",
    detail: "Coupled pitch, roll, heave, lateral load transfer & understeer gradient sweeps",
  },
  {
    code: "02",
    title: "MoTeC / AiM CSV Telemetry Correlation",
    detail: "100 Hz PCHIP monotonic alignment, channel health & ODE vs. DAQ overlay",
  },
  {
    code: "03",
    title: "Multi-Objective Pareto Optimizer",
    detail: "Automated non-dominated hardpoint, spring & damper frontier search",
  },
  {
    code: "04",
    title: "PDF Report & MATLAB Exports",
    detail: "Sign-off engineering dossiers, kinematics CSV/JSON & MAT-compatible outputs",
  },
];

/**
 * What the code actually gates above Pro. Each line is a gate, not a brochure claim:
 * creating a team and managing its seats needs the ENTERPRISE plan (api/routes/teams_routes.py:68,
 * set by the team product in billing_routes.py:243); the decision ledger and signed approvals sit
 * behind require_plan(ENTERPRISE) (api/routes/decision_routes.py:36); and the CAE interop exports -
 * FMU, Simulink, Adams - behind it too (api/routes/export_routes.py:49, 96, 151).
 *
 * Everything in PRO_DELIVERABLES is included at this tier as well, because the tier is one level
 * above PRO, so it is deliberately not repeated here.
 */
const TEAM_DELIVERABLES = [
  {
    code: "01",
    title: "Seats & Shared Workspace",
    detail: "Invite engineers, share setups and keep one workspace lineage across the team",
  },
  {
    code: "02",
    title: "Signed Approvals & Decision Ledger",
    detail: "Approval state, decision timeline and the reconstruction trail an institution signs off on",
  },
  {
    code: "03",
    title: "CAE Interop Exports",
    detail: "FMU, Simulink and MSC Adams export of the model you have built",
  },
];

/** The full-size checking state. After a while it adds a calm note and a sign-in link; it never turns into an alarm. */
export function CheckingPanel({ signIn, initialElapsedMs = 0 }: { signIn: string; initialElapsedMs?: number }) {
  const [slow, setSlow] = useState(checkIsSlow(initialElapsedMs));
  useEffect(() => {
    if (slow) return;
    const t = setTimeout(() => setSlow(true), SLOW_CHECK_HINT_MS);
    return () => clearTimeout(t);
  }, [slow]);
  return (
    <div
      aria-busy="true"
      className="w-full min-h-[160px] rounded-xl bg-slate-900/40 border border-slate-800/60 p-6 flex flex-col items-center justify-center gap-2 animate-pulse"
    >
      <span className="text-xs font-mono text-slate-400 tracking-wide">
        Verifying workspace access...
      </span>
      {slow && (
        <span data-testid="plan-gate-slow" className="text-xs text-slate-500 text-center">
          This is taking longer than usual. Your plan has not changed.{" "}
          <Link href={signIn} data-testid="plan-gate-slow-signin" className="underline hover:text-slate-300">
            Sign in again
          </Link>
        </span>
      )}
    </div>
  );
}

/**
 * Copy rule for this component: it is shared by every studio, so it never reads the pathname to pick a
 * sentence. When one page needs words the others cannot honestly say, the page passes them in - see
 * docs/ui-copy-rules.md, which also covers why a string may only be as specific as the state behind it.
 */
const UPGRADE_CTA_CLASS =
  "inline-flex items-center justify-center px-5 py-2.5 rounded-xl bg-signal hover:brightness-110 text-carbon border border-signal text-xs font-bold tracking-wide transition-colors";

/**
 * The upgrade button. It links out to Gumroad only when the resolver returned a
 * checkout this button is allowed to sell; /pricing renders as an internal link so
 * a buyer is never sent to a listing that cannot honour the purchase.
 */
function PurchaseLink({ href, label }: { href: string; label: string }) {
  if (href === PRICING_PATH) {
    return (
      <Link href={PRICING_PATH} className={UPGRADE_CTA_CLASS}>
        {label}
      </Link>
    );
  }
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className={UPGRADE_CTA_CLASS}>
      {label}
    </a>
  );
}

export default function PlanGate({ required, children, overlay = false, compact = false, feature }: PlanGateProps) {
  const { user, loading, entitlement, entitlementOutcome, sessionExpired, retryEntitlement } = useAuth();
  const pathname = usePathname();
  const signIn = signInHref(pathname);
  // One chip per page: the first compact gate to render owns it, the rest stay quiet.
  const chipId = useRef<symbol>(Symbol("access-chip"));
  const ownsChip = claimAccessChip(pathname ?? "", chipId.current);
  useEffect(() => () => releaseAccessChip(pathname ?? "", chipId.current), [pathname]);
  const requiredLevel = PLAN_LEVELS[required] ?? 1;
  // Fail closed: a purchase button renders a checkout only when the configured
  // product is one the API can honour for that button, otherwise it goes to
  // /pricing. The team button sells Team Pass per seat, so the ten-seat fixed
  // bundle is refused even though the server table knows it.
  const proCheckoutHref = resolvePurchaseLink("pro", process.env.NEXT_PUBLIC_GUMROAD_PRO_URL);
  const teamCheckoutHref = resolvePurchaseLink("team", process.env.NEXT_PUBLIC_GUMROAD_TEAM_URL);
  // A paywall is only allowed after the server has actually answered. An unresolved or
  // failed entitlement check is not an answer: a paying customer must never be shown
  // "PRO REQUIRED" because a request was slow or the check fell over.
  const state = gateState(entitlement ?? (loading ? "loading" : "ready"), user, requiredLevel);

  // A "failed" check is two different answers, and the card may only describe the one it got.
  // "session-expired" means the server answered - 401, and the refresh could not restore it - so
  // saying "the access check did not come back" is false. That case says the session ended and
  // offers the way back in. "unanswered" (a 5xx, a proxy error, a dropped connection) is the case
  // the original sentence was written for, and it keeps it word for word.
  const sessionEnded = state === "retry" && entitlementOutcome === "session-expired";
  if (state === "retry") {
    // One layer, not two: while the Session expired modal is open it is the thing that says the
    // session ended and it carries the action, so the card behind it stays out of the way.
    if (sessionEnded && sessionExpired) return null;
    if (compact && sessionEnded) {
      if (!ownsChip) return null;
      return (
        <Link
          href={signIn}
          data-testid="plan-gate-session-ended-chip"
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-signal/40 bg-signal/10 text-xs font-semibold text-signal hover:bg-signal/20"
        >
          Session ended. Sign in.
        </Link>
      );
    }
    if (compact) {
      if (!ownsChip) return null;
      return (
        <button
          type="button"
          onClick={() => void retryEntitlement()}
          aria-label="The access check did not come back. Check access again"
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-500/40 bg-slate-500/10 text-xs font-semibold text-slate-100 hover:bg-slate-500/20"
        >
          Check access again
        </button>
      );
    }
    if (sessionEnded) {
      return (
        <div
          role="status"
          aria-live="polite"
          data-testid="plan-gate-session-ended"
          className="my-8 mx-auto max-w-xl rounded-2xl bg-[#0e0f14] border border-signal/30 p-6 text-center space-y-3"
        >
          <p className="text-sm font-semibold text-white">Your session has ended</p>
          <p className="text-xs text-slate-300 leading-relaxed">
            The server answered, and it does not recognise this session any more, so this page cannot say
            whether {feature ? `"${feature}"` : "it"} is on your account. Signing in again lets you carry on.
            Nothing on your plan has changed.
          </p>
          <Link
            href={signIn}
            data-testid="plan-gate-session-ended-signin"
            className="inline-flex items-center justify-center px-4 py-2 rounded-xl bg-signal text-carbon border border-signal text-xs font-bold tracking-wide hover:brightness-110 transition-colors"
          >
            Sign in again
          </Link>
          <p className="text-xs text-slate-500">
            Still failing after signing in? Your plan is on{" "}
            <Link href="/settings#billing" className="underline hover:text-slate-300">
              settings
            </Link>
            .
          </p>
        </div>
      );
    }
    return (
      <div
        role="status"
        aria-live="polite"
        data-testid="plan-gate-retry"
        className="my-8 mx-auto max-w-xl rounded-2xl bg-[#0e0f14] border border-slate-500/30 p-6 text-center space-y-3"
      >
        <p className="text-sm font-semibold text-white">We could not confirm your plan just now</p>
        <p className="text-xs text-slate-300 leading-relaxed">
          The access check did not come back, so this page cannot say whether {feature ? `"${feature}"` : "it"} is on your
          account. Nothing has changed on your plan. Try the check again.
        </p>
        <button
          type="button"
          onClick={() => void retryEntitlement()}
          className="inline-flex items-center justify-center px-4 py-2 rounded-xl bg-signal text-carbon border border-signal text-xs font-bold tracking-wide hover:brightness-110 transition-colors"
        >
          Check again
        </button>
        <Link
          href={signIn}
          data-testid="plan-gate-signin"
          className="block text-xs font-semibold text-signal underline hover:text-white"
        >
          Sign in again
        </Link>
        <p className="text-xs text-slate-500">
          Still failing? Your plan is on{" "}
          <Link href="/settings#billing" className="underline hover:text-slate-300">
            settings
          </Link>
          .
        </p>
      </div>
    );
  }

  if (state === "checking") {
    if (compact) {
      return (
        <span
          aria-busy="true"
          className="inline-flex items-center px-2 py-0.5 rounded bg-slate-800/60 border border-slate-700/50 text-xs font-mono text-slate-400 animate-pulse"
        >
          Checking access...
        </span>
      );
    }
    return <CheckingPanel signIn={signIn} />;
  }

  if (state === "allowed") return <>{children}</>;

  const copy = PLAN_COPY[required];

  // SECURITY (P0-SEC-01): restricted content is NEVER rendered to the DOM.
  // The previous overlay mode rendered children hidden only by CSS
  // (opacity/blur/pointer-events), which any user could bypass via DevTools.
  // Overlay mode now renders an empty sized placeholder instead. Note the
  // server-side API still enforces the plan — this component is UX, not the gate.
  if (compact) {
    return (
      <Link
        href="/pricing"
        role="region"
        aria-label={`${copy.badge} plan required: ${feature || copy.desc}`}
        title={copy.desc}
        className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs font-medium transition-all hover:brightness-110 ${copy.color}`}
      >
        <span className="text-xs font-bold tracking-[0.14em] uppercase">{copy.badge}</span>
        {feature && <span className="text-gray-200">· {feature}</span>}
      </Link>
    );
  }

  if (overlay) {
    return (
      <div
        role="region"
        aria-label={`${copy.badge} plan required: ${feature || copy.desc}`}
        className="relative min-h-[240px]"
      >
        <div className="absolute inset-0 flex flex-col items-center justify-center bg-black/60 rounded-xl border border-white/5 backdrop-blur-sm">
          <span className={`text-xs font-bold tracking-[0.18em] uppercase border px-2.5 py-1 rounded-full mb-2 ${copy.color}`}>
            {copy.badge}
          </span>
          {feature && <p className="text-xs text-gray-300 mb-1">{feature}</p>}
          <p className="text-xs text-gray-400 mb-3 text-center max-w-[200px]">{copy.desc}</p>
          <Link href="/pricing"
            className="text-xs font-bold px-3 py-1.5 bg-signal text-carbon border border-signal rounded-lg hover:brightness-110 transition-colors">
            Upgrade Plan
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div
      role="region"
      aria-label={`${copy.badge} plan required`}
      className="my-8 mx-auto max-w-2xl rounded-2xl bg-[#0e0f14] border border-[#232736] p-6 sm:p-8 shadow-2xl space-y-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.06] pb-4">
        <div className="space-y-1">
          <span className={`inline-flex items-center text-xs font-mono font-bold tracking-[0.18em] uppercase border px-2.5 py-0.5 rounded-full ${copy.color}`}>
            {copy.badge} REQUIRED
          </span>
          {feature && <h2 className="text-base sm:text-lg font-bold text-white tracking-tight pt-1">{feature}</h2>}
        </div>
        <div className="text-right font-mono">
          <div className="text-xs font-bold text-signal">
            {required === "ENTERPRISE" ? "$499 / yr" : "$79 / mo"}
          </div>
          <div className="text-xs text-slate-400">
            {required === "ENTERPRISE" ? "$499 per seat / yr" : "License key required"}
          </div>
        </div>
      </div>

      <p className="text-xs sm:text-sm text-slate-300 leading-relaxed">{copy.desc}</p>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        {(required === "ENTERPRISE" ? TEAM_DELIVERABLES : PRO_DELIVERABLES).map((item) => (
          <div
            key={item.code}
            className="p-3 rounded-xl bg-[#090a0e] border border-[#1d202b] space-y-1"
          >
            <div className="flex items-center gap-2 font-mono text-xs text-signal uppercase tracking-wider font-bold">
              <span>[{item.code}]</span>
              <span className="text-slate-100 font-sans text-xs tracking-normal normal-case font-semibold">
                {item.title}
              </span>
            </div>
            <p className="text-xs text-slate-400 leading-snug">{item.detail}</p>
          </div>
        ))}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-white/[0.06]">
        {required === "ENTERPRISE" ? (
          <PurchaseLink href={teamCheckoutHref} label="Unlock Team Pass ($499 per seat/yr) ->" />
        ) : (
          <PurchaseLink href={proCheckoutHref} label="Unlock Pro Pass on Gumroad ($79/mo) ->" />
        )}
        {!user && (
          <Link
            href={signIn}
            data-testid="plan-gate-signin"
            className="inline-flex items-center justify-center px-4 py-2.5 rounded-xl bg-[#14161f] hover:bg-[#1c1f2b] border border-[#282c3d] text-slate-200 text-xs font-semibold transition-all"
          >
            Already a customer? Sign in -&gt;
          </Link>
        )}
        <Link
          href="/settings#billing"
          className="inline-flex items-center justify-center px-4 py-2.5 rounded-xl bg-[#14161f] hover:bg-[#1c1f2b] border border-[#282c3d] text-slate-200 text-xs font-semibold transition-all"
        >
          Already have a License Key? Activate -&gt;
        </Link>
      </div>
    </div>
  );
}
