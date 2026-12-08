"use client";

import React from "react";
import { LogIn, ShieldAlert } from "lucide-react";
import { usePathname } from "next/navigation";
import {
  asProblem,
  isAccessProblem,
  isSessionProblem,
  SESSION_ENDED_MESSAGE,
} from "../../lib/apiProblem";
import { signInHref } from "../../lib/signInHref";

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
  if (!p || (!isSessionProblem(p) && !isAccessProblem(p))) return null;

  const access = !isSessionProblem(p);
  const heading = access ? "This account does not have access to this run" : "Your session has ended";
  const body = access ? p.message : SESSION_ENDED_MESSAGE;

  return (
    <div
      role="alert"
      aria-live="assertive"
      data-testid="session-ended-notice"
      className={`flex flex-wrap items-center gap-3 rounded-xl border border-slate-500/40 bg-slate-900/20 px-4 py-3 text-xs text-slate-100 ${className}`}
    >
      <ShieldAlert size={16} className="shrink-0 text-slate-300" />
      <div className="min-w-0 flex-1">
        <p className="font-semibold text-slate-100">{heading}</p>
        <p className="mt-0.5 leading-relaxed text-slate-100/80">{body}</p>
        {p.requestId && (
          <p data-testid="session-ended-reference" className="mt-1 font-mono text-xs text-slate-100/70">
            Ref: {p.requestId}
          </p>
        )}
      </div>
      <a
        href={signInHref(pathname)}
        data-testid="session-ended-signin"
        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-400/60 bg-slate-300/10 px-3 py-1.5 font-bold text-slate-100 hover:bg-slate-300/20"
      >
        <LogIn size={13} />
        Sign in again
      </a>
    </div>
  );
}
