"use client";

import React from "react";
import { LogIn, ShieldAlert } from "lucide-react";
import { usePathname } from "next/navigation";
import {
  asProblem,
  isAccessProblem,
  isSessionProblem,
  trialBudgetHeading,
  trialBudgetSentence,
  SESSION_ENDED_MESSAGE,
} from "../../lib/apiProblem";
import { signInHref } from "../../lib/signInHref";
import Link from "next/link";

/**
 * The card a page shows when the API refused the call because of the session (401) or
 * the account's access (403), never because of a solver failure. It offers a way back in
 * and no Retry: retrying the same call with the same dead cookie fails the same way.
 */
export default function SessionEndedNotice({
  problem,
  className = "",
}: {
  problem: unknown;
  className?: string;
}) {
  const pathname = usePathname();
  const p = asProblem(problem);
  if (!p) return null;

  // A spent trial budget is neither a session nor an access fault: the person is signed in
  // and the plan does include the run, there is simply no budget left for it. Signing in
  // again cannot add runs, so this card offers the plan instead of a dead-end sign-in.
  const budget = p.trialBudget;
  if (budget) {
    return (
      <div
        role="alert"
        aria-live="assertive"
        data-testid="trial-budget-notice"
        className={`flex flex-wrap items-center gap-3 rounded-xl border border-amber-500/40 bg-amber-950/20 px-4 py-3 text-xs text-amber-200 ${className}`}
      >
        <ShieldAlert size={16} className="shrink-0 text-amber-400" />
        <div className="min-w-0 flex-1">
          <p className="font-semibold text-amber-200">{trialBudgetHeading(budget)}</p>
          <p className="mt-0.5 leading-relaxed text-amber-200/80">{trialBudgetSentence(budget)}</p>
          {p.requestId && (
            <p data-testid="trial-budget-reference" className="mt-1 font-mono text-xs text-amber-200/70">
              Ref: {p.requestId}
            </p>
          )}
        </div>
        <Link
          href="/pricing"
          data-testid="trial-budget-plans"
          className="inline-flex items-center gap-1.5 rounded-lg border border-amber-400/60 bg-amber-400/10 px-3 py-1.5 font-bold text-amber-100 hover:bg-amber-400/20"
        >
          See plans
        </Link>
      </div>
    );
  }

  if (!isSessionProblem(p) && !isAccessProblem(p)) return null;

  const access = !isSessionProblem(p);
  const heading = access ? "This account does not have access to this run" : "Your session has ended";
  const body = access ? p.message : SESSION_ENDED_MESSAGE;

  return (
    <div
      role="alert"
      aria-live="assertive"
      data-testid="session-ended-notice"
      className={`flex flex-wrap items-center gap-3 rounded-xl border border-amber-500/40 bg-amber-950/20 px-4 py-3 text-xs text-amber-200 ${className}`}
    >
      <ShieldAlert size={16} className="shrink-0 text-amber-400" />
      <div className="min-w-0 flex-1">
        <p className="font-semibold text-amber-200">{heading}</p>
        <p className="mt-0.5 leading-relaxed text-amber-200/80">{body}</p>
        {p.requestId && (
          <p data-testid="session-ended-reference" className="mt-1 font-mono text-xs text-amber-200/70">
            Ref: {p.requestId}
          </p>
        )}
      </div>
      <a
        href={signInHref(pathname)}
        data-testid="session-ended-signin"
        className="inline-flex items-center gap-1.5 rounded-lg border border-amber-400/60 bg-amber-400/10 px-3 py-1.5 font-bold text-amber-100 hover:bg-amber-400/20"
      >
        <LogIn size={13} />
        Sign in again
      </a>
    </div>
  );
}
