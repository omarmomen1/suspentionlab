"use client";

import React, { useContext, useState } from "react";
import {
  AlertTriangle,
  XCircle,
  HelpCircle,
  RotateCcw,
  Copy,
  CheckCircle2,
  ChevronDown,
  Info,
  Bug,
  Compass,
  LogIn,
} from "lucide-react";
import { usePathname } from "next/navigation";
import { NETWORK_CHARGE_NOTE, NETWORK_FAILURE_MESSAGE, SESSION_ENDED_MESSAGE, trialBudgetFrom, trialBudgetHeading, trialBudgetSentence } from "../../lib/apiProblem";
import { signInHref } from "../../lib/signInHref";
import { sessionSignInSurfaces } from "../../lib/sessionSurface";
import { isUnansweredProblem } from "../../lib/apiProblem";
import { AuthContext } from "../../contexts/AuthContext";

export interface ParsedEngineeringError {
  cause: string;
  impact: string;
  nextAction: string;
  what: string;
  where: string;
  why: string;
  whatToDo: string;
  // 5 Explicit Engineering Failure Factors
  whatFailed: string;
  whyFailed: string;
  whatRemainsValid: string;
  whatCannotBeClaimed: string;
  whatUserCanDoNext: string;
  code?: string;
  requestId?: string;
  rawDetails?: string;
  severity: "FATAL" | "DIVERGENCE" | "VALIDATION" | "SYSTEM" | "SESSION" | "ACCESS" | "NETWORK" | "BUDGET";
  /** The API refused the request because the sign-in session is gone. Never a solver fault. */
  sessionEnded?: boolean;
  /** The account is signed in but is not entitled to this run (403). */
  accessDenied?: boolean;
  /** The trial's own budget is spent or expired: not access, not the session. */
  trialBudget?: boolean;
  budgetHeading?: string;
  budgetBody?: string;
  /** The request never reached the server: no status exists, because nothing answered. */
  networkFailure?: boolean;
}

export function parseEngineeringError(err: unknown): ParsedEngineeringError {
  if (!err) {
    return {
      cause: "An unhandled runtime exception occurred in the simulation pipeline.",
      impact: "Numerical state integration was interrupted before convergence.",
      nextAction: "Review system logs and retry the simulation.",
      what: "Simulation Pipeline",
      where: "Runtime Environment",
      why: "An unhandled runtime exception occurred in the simulation pipeline.",
      whatToDo: "Review system logs and retry the simulation.",
      whatFailed: "Simulation Pipeline Execution",
      whyFailed: "An unhandled runtime exception occurred in the simulation pipeline.",
      whatRemainsValid: "Workspace vehicle model templates and previously saved setups.",
      whatCannotBeClaimed: "Convergence and derived KPIs for the interrupted run.",
      whatUserCanDoNext: "Review system logs, verify parameter values, and retry.",
      severity: "SYSTEM",
    };
  }

  const errString = typeof err === "string" ? err : (err as any)?.message || JSON.stringify(err);
  let parsedJson: any = null;

  try {
    const jsonMatch = errString.match(/\{[\s\S]*\}/);
    if (jsonMatch) {
      parsedJson = JSON.parse(jsonMatch[0]);
    }
  } catch {}

  const detail = parsedJson?.detail || errString;
  // Only a reference the server actually sent. A made-up "req-" string matches nothing in
  // the API log, so a support engineer chasing it finds nothing and the user quotes a
  // number that never existed. No server reference means no reference is shown.
  const requestId = parsedJson?.request_id || (err as any)?.requestId || undefined;
  // The status the caller passed through, or the one in the problem document.
  const status =
    typeof (err as any)?.status === "number"
      ? ((err as any).status as number)
      : typeof parsedJson?.status === "number"
        ? (parsedJson.status as number)
        : undefined;
  const code = parsedJson?.type
    ? parsedJson.type.split("/").pop()
    : (err as any)?.code || undefined;

  // 0. The session, not the solver. A 401 or a credential-rejection code means the API
  // refused the request before any solver ran. Calling that a numerical pipeline failure
  // and offering Retry describes a product fault that did not happen, and Retry cannot
  // succeed with the same dead session.
  const detailText = typeof detail === "string" ? detail : JSON.stringify(detail);

  // No answer arrived from the server. That is not a solver failure and it has no
  // status, type or reference to show, so it gets its own answer instead of the
  // solver's diagnostics. What it must NOT say is that nothing ran: a dropped
  // connection is also what a request that reached the API and was still solving
  // looks like, and the page cannot tell those apart.
  // A page that stored the sentence as a string has still got a request that never got
  // an answer, not a solver failure. The sentence is ours, so it can be recognised.
  const storedAsSentence = typeof err === "string" && err.trim() === NETWORK_FAILURE_MESSAGE;
  if ((err as any)?.network === true || storedAsSentence || isUnansweredProblem({ status, requestId, code })) {
    return {
      cause: "The page received no answer from the server, so this request has no result.",
      impact:
        "Whether the solver ran cannot be known from here: the request may never have arrived, or it may have arrived and finished after the connection dropped. If it ran, it counts as the one run it was, and a retry is a new run.",
      nextAction: NETWORK_FAILURE_MESSAGE,
      what: "Network request",
      where: "Browser to API",
      why: "No response was received from the API.",
      whatToDo: NETWORK_FAILURE_MESSAGE,
      whatFailed: "No answer arrived from the server",
      whyFailed: "The connection dropped, or the request never left the browser.",
      whatRemainsValid: "The vehicle, setup and inputs on this page. Nothing was changed.",
      whatCannotBeClaimed: "Any result from this request. The page never received one.",
      whatUserCanDoNext: "Try again in a few seconds. A retry is a new run.",
      requestId,
      rawDetails: detailText,
      severity: "NETWORK",
      networkFailure: true,
    };
  }
  const SESSION_CODES = new Set([
    "auth_required",
    "invalid_api_key",
    "token_invalid",
    "token_expired",
    "token_revoked",
    "http_401",
  ]);
  const sessionProblem =
    status === 401 || (status === undefined && Boolean(code) && SESSION_CODES.has(String(code)));

  if (sessionProblem) {
    return {
      cause: "The API refused this request because the sign-in session is no longer valid.",
      impact: "Nothing was simulated. The solver never ran, so no engineering result was lost.",
      nextAction: SESSION_ENDED_MESSAGE,
      what: "Sign-in session",
      where: "Request authentication",
      why: "The session was rejected before the request reached the solver.",
      whatToDo: "Sign in again, then run the simulation.",
      whatFailed: "Sign-in session",
      whyFailed: detailText || "The API rejected the session.",
      whatRemainsValid: "The vehicle, setup and inputs on this page. Nothing was changed.",
      whatCannotBeClaimed: "Any result from this run. The solver did not start.",
      whatUserCanDoNext: "Sign in again, then run the simulation.",
      code,
      requestId,
      rawDetails: detailText,
      severity: "SESSION",
      sessionEnded: true,
    };
  }

  // A 403 whose detail is the trial's own budget is not an access answer and not a session
  // one: the person is signed in, the plan includes the run, and the evaluation has used
  // what it was given. "Sign in again" cannot add runs, so it is not offered here.
  // The detail the API sent, whether it arrived inside a thrown problem string or on the
  // ApiProblem object a page kept.
  const budget = trialBudgetFrom(status, (err as any)?.detail ?? parsedJson?.detail);
  if (budget) {
    return {
      cause: budget.expired
        ? "The evaluation period for this account has ended."
        : "The evaluation has used all of its solver runs.",
      impact: "Nothing was simulated. The solver never ran, so no engineering result was lost.",
      nextAction: "See the plans, or ask for the evaluation to be extended.",
      what: "Evaluation budget",
      where: "Trial runs and trial duration",
      why: budget.message,
      whatToDo: "Signing in again will not add runs. Upgrade, or ask for an extension.",
      whatFailed: trialBudgetHeading(budget),
      whyFailed: budget.message,
      whatRemainsValid: "The vehicle, setup and inputs on this page. Nothing was changed.",
      whatCannotBeClaimed: "Any result from this run. The solver did not start.",
      whatUserCanDoNext: "Signing in again will not add runs or time. Upgrade, or contact enterprise@suspensionlab.pro.",
      code,
      requestId,
      rawDetails: detailText,
      severity: "BUDGET",
      trialBudget: true,
      budgetHeading: trialBudgetHeading(budget),
      budgetBody: trialBudgetSentence(budget),
    };
  }

  // A 403 is an answer about the account, not about the session: the person is signed in
  // and this plan or role does not include the run. Retrying changes nothing either.
  if (status === 403) {
    return {
      cause: "The account is signed in but is not entitled to this run.",
      impact: "Nothing was simulated. The solver never ran.",
      nextAction: "Sign in with an account that includes this run, or check the plan.",
      what: "Account access",
      where: "Plan and permission check",
      why: detailText || "The API refused the request for this account.",
      whatToDo: "Sign in with an account that includes this run, or check the plan.",
      whatFailed: "Account access to this run",
      whyFailed: detailText || "The account does not include this run.",
      whatRemainsValid: "The vehicle, setup and inputs on this page. Nothing was changed.",
      whatCannotBeClaimed: "Any result from this run. The solver did not start.",
      whatUserCanDoNext: "Sign in with an account that includes this run, or check the plan.",
      code,
      requestId,
      rawDetails: detailText,
      severity: "ACCESS",
      accessDenied: true,
    };
  }

  // 1. Negative Mass / Zero Damping Physics Rules
  if (detail.toLowerCase().includes("mass cannot be negative") || detail.toLowerCase().includes("negative mass") || detail.toLowerCase().includes("mass is too low")) {
    const cause = "Physical mass specified as non-positive (m_s <= 0 or m_u <= 0). Real inertial matrices must remain strictly positive-definite.";
    const impact = "Inertial acceleration division by non-positive mass causes immediate state-space numerical singularity.";
    const nextAction = "Specify realistic positive vehicle masses (e.g. sprung mass m_s in [150, 1200] kg, unsprung mass m_u in [20, 80] kg).";
    return {
      cause,
      impact,
      nextAction,
      what: "Rigid Body Inertial Matrix",
      where: "Parameter `m_s` (Sprung Mass) / `m_u` (Unsprung Mass)",
      why: cause,
      whatToDo: nextAction,
      whatFailed: "Rigid Body Inertia Matrix (m_s / m_u <= 0)",
      whyFailed: cause,
      whatRemainsValid: "Static geometry, linkage coordinates, and tire spring stiffness definitions.",
      whatCannotBeClaimed: "Any dynamic transient response, natural frequency, or damping ratio.",
      whatUserCanDoNext: nextAction,
      code: "INERTIA_INVALID",
      requestId,
      rawDetails: detail,
      severity: "VALIDATION",
    };
  }

  if (detail.toLowerCase().includes("undamped system") || detail.toLowerCase().includes("c = 0") || detail.toLowerCase().includes("zero damping")) {
    const cause = "Zero or negligible damping coefficient (c = 0 Ns/m) eliminates energy dissipation from the quarter car system.";
    const impact = "Pure imaginary system eigenvalues (+/- j*omega_n) cause unbounded state resonance and solver divergence.";
    const nextAction = "Increase damping coefficient c >= 800 Ns/m to achieve minimum damping ratio zeta_s >= 0.20.";
    return {
      cause,
      impact,
      nextAction,
      what: "Damped Harmonic Oscillator",
      where: "Parameter `c` (Damper Rate) / `zeta_s` (Damping Ratio)",
      why: cause,
      whatToDo: nextAction,
      whatFailed: "Suspension Damper Energy Dissipation (c = 0)",
      whyFailed: cause,
      whatRemainsValid: "Static wheel rate, spring rate k_s, and geometric roll centers.",
      whatCannotBeClaimed: "Ride comfort index, settling time, or crest stability.",
      whatUserCanDoNext: nextAction,
      code: "UNDAMPED_RESONANCE",
      requestId,
      rawDetails: detail,
      severity: "DIVERGENCE",
    };
  }

  // 2. Numerical Divergence / Step Size Underflow
  if (detail.toLowerCase().includes("step size underflow") || detail.toLowerCase().includes("diverge") || detail.toLowerCase().includes("singularity")) {
    const cause = "Adaptive step size underflow in scipy.integrate.solve_ivp (local truncation error exceeded tolerances).";
    const impact = "Explicit RK45 integrator halted due to stiff system matrix; trajectory cannot advance.";
    const nextAction = "Switch solver formulation to stiff Radau/BDF method or adjust damping to condition the stiffness matrix.";
    return {
      cause,
      impact,
      nextAction,
      what: "Adaptive ODE Integrator (scipy.solve_ivp)",
      where: "Solver Integration Loop (RK45 / Radau)",
      why: cause,
      whatToDo: nextAction,
      whatFailed: "Adaptive ODE State Integration (Step-Size Underflow)",
      whyFailed: cause,
      whatRemainsValid: "Pre-divergence time-history steps, static equilibrium state, and parameter bounds.",
      whatCannotBeClaimed: "Post-event transient trajectory, peak tire deflection, or full cycle settling time.",
      whatUserCanDoNext: nextAction,
      code: "SOLVER_DIVERGENCE",
      requestId,
      rawDetails: detail,
      severity: "DIVERGENCE",
    };
  }

  // 3. The plan's allowance refused this run. The status decides which refusal this is, not the
  //    words in the message: 402 is the month's allowance and 429 is the concurrency cap.
  //    Matching on text is what made a lease refusal read as a quota problem, and it is what
  //    threw away the server's own sentence - the only text that knows which guard fired.
  // Only a sentence counts as the server's answer. A body with no detail at all leaves the raw
  // JSON here, and reading that out to a visitor would be the same fault in a new costume.
  const rawDetail = typeof detail === "string" ? detail.trim() : "";
  const serverSentence = rawDetail && !rawDetail.startsWith("{") ? rawDetail : "";
  const looksLikeAllowanceRefusal =
    detailText.toLowerCase().includes("rate limit") ||
    detailText.toLowerCase().includes("quota") ||
    detailText.toLowerCase().includes("429");
  if (status === 402 || status === 429 || looksLikeAllowanceRefusal) {
    const quotaRefusal = status === 402 || (!status && /quota/i.test(detailText));
    const fallbackCause = quotaRefusal
      ? "This workspace has used its monthly simulation allowance."
      : "This account's concurrency limit is already in use by a run that has not finished.";
    // The server's sentence wins when it sent one. "Your plan allows 1 run at a time" or
    // "500 of 500 runs used" is the refusal that actually happened; the fallback above covers
    // only a body that carries no usable detail.
    const cause = serverSentence || fallbackCause;
    const impact =
      "The run was not started: the request was throttled before any solver ran, so nothing was computed and no allowance was spent on it.";
    const nextAction = quotaRefusal
      ? "Wait for the allowance to reset, or upgrade the plan for more runs."
      : "Wait for that run to finish, then run this again.";
    return {
      cause,
      impact,
      nextAction,
      what: "Compute Governance & Worker Quota",
      where: quotaRefusal
        ? "Plan allowance (monthly simulation quota)"
        : "Concurrency cap (admission control)",
      why: cause,
      whatToDo: nextAction,
      whatFailed: quotaRefusal ? "Monthly simulation allowance" : "Concurrency slot",
      whyFailed: cause,
      whatRemainsValid: "Every earlier result on this page, and the inputs you set.",
      whatCannotBeClaimed: "Any result from this run: it was refused before it started.",
      whatUserCanDoNext: nextAction,
      code: quotaRefusal ? "QUOTA_EXCEEDED" : "CONCURRENCY_CAP",
      requestId,
      rawDetails: detailText,
      severity: "SYSTEM",
    };
  }

  // 4. General RFC 7807 Validation Error
  let detailObj: any = null;
  if (typeof detail === "string") {
    try {
      detailObj = JSON.parse(detail);
    } catch {}
  }

  const errorsList = parsedJson?.errors || detailObj?.errors || (Array.isArray(detailObj) ? detailObj : null);
  if (errorsList && Array.isArray(errorsList) && errorsList.length > 0) {
    const firstErr = errorsList[0];
    const loc = Array.isArray(firstErr.loc) ? firstErr.loc.join(" -> ") : "Request Payload";
    const cause = firstErr.msg || "Input parameter failed boundary or type constraint validation.";
    const impact = "Payload rejected by schema contract validation before physics solver initialization.";
    const nextAction = "Review input parameter bounds and enter a valid engineering value.";
    return {
      cause,
      impact,
      nextAction,
      what: "API Schema Contract Verification",
      where: loc,
      why: cause,
      whatToDo: nextAction,
      whatFailed: `Parameter Validation Failure at ${loc}`,
      whyFailed: cause,
      whatRemainsValid: "Unmodified workspace parameters, vehicle geometry, and historical results.",
      whatCannotBeClaimed: "Simulation feasibility with out-of-bounds parameters.",
      whatUserCanDoNext: nextAction,
      code: firstErr.type || "VALIDATION_FAILED",
      requestId: detailObj?.request_id || requestId,
      rawDetails: typeof detail === "string" ? detail : JSON.stringify(detail),
      severity: "VALIDATION",
    };
  }

  // Fallback parsed error
  const fallbackCause = detail.slice(0, 300);
  const fallbackImpact = "Solver execution interrupted before KPI extraction.";
  const fallbackAction = "Verify input parameters or test in Sandbox mode.";
  return {
    cause: fallbackCause,
    impact: fallbackImpact,
    nextAction: fallbackAction,
    what: "Simulation Pipeline Execution",
    where: "Backend Solver Service",
    why: fallbackCause,
    whatToDo: fallbackAction,
    whatFailed: "Numerical Solver Execution",
    whyFailed: fallbackCause,
    whatRemainsValid: "Baseline vehicle definition and telemetry cache.",
    whatCannotBeClaimed: "KPI accuracy and dynamic stability for this configuration.",
    whatUserCanDoNext: fallbackAction,
    code,
    requestId,
    rawDetails: detail,
    severity: "FATAL",
  };
}

export interface EngineeringErrorDisplayProps {
  error: unknown;
  onRetry?: () => void;
  onDismiss?: () => void;
  retryCount?: number;
}

export default function EngineeringErrorDisplay({
  error,
  onRetry,
  onDismiss,
  retryCount = 0,
}: EngineeringErrorDisplayProps) {
  const [showRaw, setShowRaw] = useState(false);
  const [copied, setCopied] = useState(false);
  const pathname = usePathname();
  // Read above every early return: a hook called after one changes the hook order
  // between the empty, network and session renders.
  const auth = useContext(AuthContext);

  if (!error) return null;

  const diag = parseEngineeringError(error);

  if (diag.networkFailure) {
    return (
      <div
        role="alert"
        aria-live="assertive"
        data-testid="engineering-error-network"
        className="p-5 rounded-2xl bg-[#111116] border border-white/15 text-white shadow-2xl space-y-3 my-4 animate-in fade-in zoom-in-95 duration-150"
      >
        <div className="flex items-start gap-2.5">
          <div className="w-8 h-8 rounded-xl bg-white/10 border border-white/20 flex items-center justify-center shrink-0">
            <AlertTriangle size={18} className="text-gray-300" />
          </div>
          <div>
            <h3 className="font-extrabold text-sm text-white tracking-tight">The server is not answering yet</h3>
            <p className="mt-1 text-xs leading-relaxed text-gray-300">{NETWORK_FAILURE_MESSAGE}</p>
            <p data-testid="engineering-error-network-charge" className="mt-1 text-xs leading-relaxed text-gray-400">
              {NETWORK_CHARGE_NOTE}
            </p>
          </div>
        </div>
        <div className="flex items-center justify-end gap-2 pt-2 border-t border-white/[0.06]">
          {onDismiss && (
            <button
              onClick={onDismiss}
              className="px-3 py-1.5 bg-white/5 hover:bg-white/10 text-gray-300 font-bold text-xs rounded-xl border border-white/10 transition-all"
            >
              Cancel
            </button>
          )}
          {onRetry && (
            <button
              onClick={onRetry}
              data-testid="engineering-error-network-retry"
              className="px-4 py-1.5 bg-signal text-carbon border border-signal font-bold text-xs rounded-xl hover:bg-[#d6f56e] flex items-center gap-1.5 transition-colors"
            >
              <RotateCcw size={13} />
              Retry
            </button>
          )}
        </div>
      </div>
    );
  }

  // A session or access refusal is not an engineering failure. It gets one sentence, a
  // way back in, and no Retry button: the same call with the same session fails again.
  if (diag.sessionEnded || diag.accessDenied || diag.trialBudget) {
    const budget = Boolean(diag.trialBudget);
    const access = !budget && Boolean(diag.accessDenied);
    // One event, one sign-in surface: the modal that re-authenticates in place is the
    // surface when it is up, and this card then states what happened without offering a
    // second, weaker route (its link navigates away and leaves the work behind). A spent
    // budget gets no sign-in surface at all: there is nothing to re-authenticate.
    const surfaces = budget
      ? { cardDismiss: Boolean(onDismiss), cardSignIn: false }
      : sessionSignInSurfaces({
          sessionProblem: !access,
          modalOpen: Boolean(auth?.sessionExpired),
        });
    return (
      <div
        role="alert"
        aria-live="assertive"
        data-testid="engineering-error-session"
        className="p-5 rounded-2xl bg-[#111116] border border-slate-500/40 text-white shadow-2xl space-y-3 my-4 animate-in fade-in zoom-in-95 duration-150"
      >
        <div className="flex items-start gap-2.5">
          <div className="w-8 h-8 rounded-xl bg-slate-500/20 border border-slate-500/40 flex items-center justify-center shrink-0">
            <XCircle size={18} className="text-slate-300" />
          </div>
          <div>
            <h3 className="font-extrabold text-sm text-white tracking-tight">
              {budget
                ? diag.budgetHeading
                : access
                  ? "This account does not have access to this run"
                  : "This run did not start: your session ended"}
            </h3>
            <p className="mt-1 text-xs leading-relaxed text-gray-300">
              {/* The heading already says the session ended; repeating it here said it twice. */}
              {budget ? diag.budgetBody : access ? diag.whyFailed : diag.whatToDo}
            </p>
            {diag.requestId && (
              <div className="mt-1 text-xs font-mono text-gray-400">
                Ref: <span className="text-gray-300">{diag.requestId}</span>
              </div>
            )}
          </div>
        </div>
        <div className="flex items-center justify-end gap-2 pt-2 border-t border-white/[0.06]">
          {surfaces.cardDismiss && onDismiss && (
            <button
              onClick={onDismiss}
              className="px-3 py-1.5 bg-white/5 hover:bg-white/10 text-gray-300 font-bold text-xs rounded-xl border border-white/10 transition-all"
            >
              Cancel
            </button>
          )}
          {budget && (
            <a
              href="/pricing"
              data-testid="engineering-error-plans"
              className="px-4 py-1.5 bg-amber-400 text-carbon font-bold text-xs rounded-xl hover:bg-amber-300 flex items-center gap-1.5 transition-colors"
            >
              See plans
            </a>
          )}
          {surfaces.cardSignIn && (
            <a
              href={signInHref(pathname)}
              data-testid="engineering-error-signin"
              className="px-4 py-1.5 bg-slate-300 text-carbon font-bold text-xs rounded-xl hover:bg-slate-200 flex items-center gap-1.5 transition-colors"
            >
              <LogIn size={13} />
              Sign in again
            </a>
          )}
        </div>
      </div>
    );
  }

  const getSeverityBadge = () => {
    switch (diag.severity) {
      case "DIVERGENCE":
        return "bg-black/30 border-signal/50 text-zinc-100";
      case "VALIDATION":
        return "bg-blue-950/70 border-blue-500/50 text-blue-300";
      case "FATAL":
      default:
        return "bg-rose-950/70 border-rose-500/50 text-rose-300";
    }
  };

  const copyDiagnostics = () => {
    const text = `SUSPENSIONLAB ENGINEERING FAILURE DIAGNOSTICS:
1. WHAT FAILED: ${diag.whatFailed}
2. WHY: ${diag.whyFailed}
3. WHAT REMAINS VALID: ${diag.whatRemainsValid}
4. WHAT CANNOT BE CLAIMED: ${diag.whatCannotBeClaimed}
5. WHAT THE USER CAN DO NEXT: ${diag.whatUserCanDoNext}

SYSTEM CONTEXT:
CAUSE: ${diag.cause}
IMPACT: ${diag.impact}
SUBSYSTEM: ${diag.where}
ERROR CODE: ${diag.code || "SIMULATION_ERROR"}
REQUEST ID: ${diag.requestId || "N/A"}
SEVERITY: ${diag.severity}
RAW DETAILS: ${diag.rawDetails || "N/A"}`;
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div
      role="alert"
      aria-live="assertive"
      className="p-5 rounded-2xl bg-[#111116] border border-rose-500/50 text-white shadow-2xl space-y-4 my-4 animate-in fade-in zoom-in-95 duration-150"
    >
      {/* Header */}
      <div className="flex items-start justify-between gap-3 border-b border-white/[0.08] pb-3">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-xl bg-rose-500/20 border border-rose-500/40 flex items-center justify-center shrink-0">
            <XCircle size={18} className="text-rose-400" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h3 className="font-extrabold text-sm text-white tracking-tight">
                Engineering Solver Diagnostics &amp; Failure Analysis
              </h3>
              <span className={`px-2 py-0.5 rounded-full text-xs font-mono font-bold border ${getSeverityBadge()}`}>
                {diag.severity}
              </span>
            </div>
            <div className="text-xs font-mono text-gray-400 mt-0.5">
              {diag.requestId && (
                <>
                  Ref: <span className="text-gray-300">{diag.requestId}</span>
                </>
              )}
              {diag.requestId && diag.code && <span> | </span>}
              {diag.code && (
                <>
                  Code: <span className="text-signal">{diag.code}</span>
                </>
              )}
              {retryCount > 0 && <span className="ml-2 text-signal font-bold">(Attempt #{retryCount})</span>}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={copyDiagnostics}
            className="px-2.5 py-1 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-xs font-mono text-gray-300 flex items-center gap-1.5 transition-colors"
            title="Copy structured diagnostics for audit or bug report"
          >
            {copied ? <CheckCircle2 size={12} className="text-signal" /> : <Copy size={12} />}
            {copied ? "Copied" : "Copy Diagnostics"}
          </button>
          {onDismiss && (
            <button
              onClick={onDismiss}
              aria-label="Dismiss error"
              className="p-1 rounded-lg bg-white/5 hover:bg-white/10 text-gray-400 hover:text-white transition-colors"
            >
              ✕
            </button>
          )}
        </div>
      </div>

      {/* 5 Explicit Engineering Failure Factors */}
      <div className="space-y-2.5">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs font-mono">
          {/* 1. WHAT FAILED */}
          <div className="p-3 rounded-xl bg-rose-950/20 border border-rose-500/30 space-y-1">
            <span className="text-xs uppercase font-bold text-rose-400 flex items-center gap-1.5">
              <Bug size={12} /> 1. What Failed
            </span>
            <p className="text-gray-200 font-semibold leading-relaxed font-sans text-xs">{diag.whatFailed}</p>
            {diag.where && diag.where !== "Runtime Environment" && (
              <div className="text-xs text-zinc-400 font-mono flex items-center gap-1 pt-1">
                <Compass size={10} className="text-zinc-400" />
                <span>Location: {diag.where}</span>
              </div>
            )}
          </div>

          {/* 2. WHY */}
          <div className="p-3 rounded-xl bg-black/30 border border-signal/30 space-y-1">
            <span className="text-xs uppercase font-bold text-signal flex items-center gap-1.5">
              <HelpCircle size={12} /> 2. Why It Failed
            </span>
            <p className="text-gray-200 leading-relaxed font-sans text-xs">{diag.whyFailed}</p>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs font-mono">
          {/* 3. WHAT REMAINS VALID */}
          <div className="p-3 rounded-xl bg-black/30 border border-signal/30 space-y-1">
            <span className="text-xs uppercase font-bold text-signal flex items-center gap-1.5">
              <CheckCircle2 size={12} /> 3. What Remains Valid
            </span>
            <p className="text-zinc-300 leading-relaxed font-sans text-xs">{diag.whatRemainsValid}</p>
          </div>

          {/* 4. WHAT CANNOT BE CLAIMED */}
          <div className="p-3 rounded-xl bg-black/30 border border-signal/30 space-y-1">
            <span className="text-xs uppercase font-bold text-signal flex items-center gap-1.5">
              <AlertTriangle size={12} /> 4. What Cannot Be Claimed
            </span>
            <p className="text-zinc-300 leading-relaxed font-sans text-xs">{diag.whatCannotBeClaimed}</p>
          </div>
        </div>

        {/* 5. WHAT THE USER CAN DO NEXT */}
        <div className="p-3 rounded-xl bg-black/30 border border-signal/30 space-y-1">
          <span className="text-xs uppercase font-bold text-signal flex items-center gap-1.5">
            <Info size={12} /> 5. What You Can Do Next
          </span>
          <p className="text-signal font-semibold leading-relaxed font-sans text-xs">{diag.whatUserCanDoNext}</p>
        </div>
      </div>

      {/* Action Bar & Raw Trace Toggle */}
      <div className="flex items-center justify-between pt-2 border-t border-white/[0.06]">
        <button
          onClick={() => setShowRaw((v) => !v)}
          className="text-xs font-mono text-gray-400 hover:text-white flex items-center gap-1 transition-colors"
        >
          <ChevronDown size={13} className={`transition-transform ${showRaw ? "rotate-180" : ""}`} />
          {showRaw ? "Hide Raw Stack Trace" : "View Raw Backend Stack Trace"}
        </button>

        <div className="flex items-center gap-2">
          {onDismiss && (
            <button
              onClick={onDismiss}
              className="px-3 py-1.5 bg-white/5 hover:bg-white/10 text-gray-300 font-bold text-xs rounded-xl border border-white/10 transition-all"
            >
              Cancel
            </button>
          )}
          {onRetry && (
            <button
              onClick={onRetry}
              className="px-4 py-1.5 bg-signal text-carbon border border-signal font-bold text-xs rounded-xl hover:bg-[#d6f56e] flex items-center gap-1.5 transition-colors"
            >
              <RotateCcw size={13} />
              Retry Simulation
            </button>
          )}
        </div>
      </div>

      {showRaw && (
        <div className="p-3 rounded-xl bg-black/60 border border-white/5 font-mono text-xs text-gray-400 whitespace-pre-wrap overflow-x-auto max-h-48 custom-scrollbar">
          {diag.rawDetails || "No raw details available."}
        </div>
      )}
    </div>
  );
}
