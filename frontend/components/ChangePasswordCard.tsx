"use client";
import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch } from "../lib/api";
import { finishPasswordChange } from "../lib/passwordChanged";
import { useAuth } from "../contexts/AuthContext";

/**
 * Change the signed-in account's password from Settings > Security & Sessions.
 *
 * Until this existed the panel told the reader to email support, so an account whose password was
 * disclosed had no way to rotate it - and no paying customer had a way to change one either.
 *
 * The endpoint is `POST /api/v1/auth/change-password` with `{ current_password, new_password }`; it
 * verifies the current password, sets the new one, and revokes every session the account holds.
 *
 * The sentences below are mapped from status and from the response's `loc`, not from the route's
 * exact wording: the measurements behind them were taken against a stub speaking that contract, so
 * a 401 body or a 400 for a weak new password that reads differently than expected would show a
 * sentence that needs a one-line correction. That has not been seen against the live route yet.
 */

export const CHANGE_PASSWORD_ENDPOINT = "/api/v1/auth/change-password";

/** The server's minimum, repeated here so the form can state its own rule before submit. */
export const MIN_PASSWORD_LENGTH = 12;

/** What a failed attempt means for the reader, which differs by failure. */
export type ChangePasswordProblem = {
  field: "current" | "next" | "confirm" | null;
  message: string;
};

const CURRENT_WRONG = "That current password is not right, so nothing was changed.";

/**
 * Map a refusal to a sentence and a field.
 *
 * The two failures need different actions: a wrong current password means retype the old one, a
 * rejected new password means pick a different new one. "An error occurred" collapses them.
 */
export function problemFromResponse(status: number, body: unknown): ChangePasswordProblem {
  const detail = (body as { detail?: unknown } | null)?.detail;
  // FastAPI's field errors arrive as a list of { loc, msg }.
  if (Array.isArray(detail)) {
    const first = detail[0] as { loc?: unknown[]; msg?: string } | undefined;
    const where = Array.isArray(first?.loc) ? String(first?.loc[first.loc.length - 1] ?? "") : "";
    const field = where.includes("current") ? "current" : where.includes("new") ? "next" : null;
    return { field, message: first?.msg ?? "The new password was not accepted. Nothing was changed." };
  }
  // A 401 from this route is the wrong current password. A 401 that says the request itself was
  // unauthenticated is a session that ended, which is a different sentence and a different action.
  const said = typeof detail === "string" ? detail : "";
  if (status === 401 && /auth_required|not authenticated|missing .*token/i.test(said)) {
    return {
      field: null,
      message: "Your session has ended, so the password was not changed. Sign in again and retry.",
    };
  }
  if (status === 401 || status === 403) return { field: "current", message: CURRENT_WRONG };
  if (status === 400 || status === 422) {
    return {
      field: "next",
      message: typeof detail === "string" ? detail : "The new password was not accepted. Nothing was changed.",
    };
  }
  return {
    field: null,
    message:
      status >= 500
        ? "The server did not answer the change, so the password is unchanged. Try again in a moment."
        : "The password was not changed.",
  };
}

/**
 * What the form refuses before it asks the server, and why.
 *
 * The server still decides everything: this is so the reader hears the rule it already knows before a
 * round trip rather than after a rejection. The audit that found the reuse hole found it because a
 * new password equal to the current one went straight to the success alert.
 */
export function validateChange(current: string, next: string, confirm: string): ChangePasswordProblem | null {
  if (!current || !next || !confirm) {
    return {
      field: !current ? "current" : !next ? "next" : "confirm",
      message: "Fill in all three fields: the password you have now, and the new one twice.",
    };
  }
  if (next !== confirm) {
    return { field: "confirm", message: "The two new passwords are not the same." };
  }
  if (next.length < MIN_PASSWORD_LENGTH) {
    return {
      field: "next",
      message: `The new password needs at least ${MIN_PASSWORD_LENGTH} characters.`,
    };
  }
  if (next === current) {
    return {
      field: "next",
      message: "The new password is the same as the current one. Choose a different one.",
    };
  }
  return null;
}

export default function ChangePasswordCard() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const { logout } = useAuth();
  const router = useRouter();
  const inFlight = useRef(false);
  const [problem, setProblem] = useState<ChangePasswordProblem | null>(null);
  const [changed, setChanged] = useState<string | null>(null);

  const fieldClass = (field: ChangePasswordProblem["field"]) =>
    `w-full px-3 py-2 rounded-lg bg-surface-sunken border text-sm text-white placeholder:text-zinc-600 focus:outline-none ${
      problem?.field === field ? "border-red-500/60" : "border-line focus:border-signal/50"
    }`;

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    // One submit per change. `busy` alone is not enough: it is state, and a vault fill followed by a
    // submit can reach here twice before React has re-rendered with the new value, which on a live
    // account would be a second password change with a current password that is no longer current.
    if (inFlight.current) return;
    inFlight.current = true;
    setProblem(null);
    setChanged(null);
    const refused = validateChange(current, next, confirm);
    if (refused) {
      setProblem(refused);
      inFlight.current = false;
      return;
    }
    setBusy(true);
    try {
      const res = await apiFetch(CHANGE_PASSWORD_ENDPOINT, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ current_password: current, new_password: next }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) {
        // The fields keep what was typed, including the new one: retyping a long password because a
        // server rejected the old one is the thing that makes people choose short passwords.
        setProblem(problemFromResponse(res.status, body));
        return;
      }
      // The account's sessions were revoked by the change, so say that rather than only "saved".
      setChanged(
        "Password changed. Every session on this account was ended, including this one, so sign in again with the new password.",
      );
      setCurrent("");
      setNext("");
      setConfirm("");
      // The server ended the session this browser was using, so end it here too rather than
      // leaving a signed-in shell behind a session the account no longer has. The login page
      // carries the same sentence, so the reader sees it after the redirect.
      await finishPasswordChange(logout, router.replace);
    } catch {
      setProblem({
        field: null,
        message: "The change did not reach the server, so the password is unchanged. Check the connection and try again.",
      });
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  return (
    <div data-testid="change-password" className="p-4 rounded-xl bg-surface-sunken border border-line-soft">
      <p className="text-xs font-bold text-white uppercase tracking-wider m-0">Change password</p>
      <p className="text-xs text-zinc-400 mt-1 mb-3 max-w-md">
        Changing it ends every session on this account, so anything else signed in has to sign in again.
      </p>
      <form onSubmit={onSubmit} className="space-y-3 max-w-sm" noValidate>
        <label className="block">
          <span className="text-xs text-zinc-400">Current password</span>
          <input
            type="password"
            name="current-password"
            autoComplete="current-password"
            required
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
            className={fieldClass("current")}
            aria-invalid={problem?.field === "current"}
          />
        </label>
        <label className="block">
          <span className="text-xs text-zinc-400">New password</span>
          <input
            type="password"
            name="new-password"
            autoComplete="new-password"
            required
            minLength={MIN_PASSWORD_LENGTH}
            value={next}
            onChange={(e) => setNext(e.target.value)}
            className={fieldClass("next")}
            aria-invalid={problem?.field === "next"}
          />
          <span className="text-xs text-zinc-500" data-testid="new-password-rule">
            At least {MIN_PASSWORD_LENGTH} characters, and not the password you have now.
          </span>
        </label>
        <label className="block">
          <span className="text-xs text-zinc-400">New password again</span>
          <input
            type="password"
            name="confirm-password"
            autoComplete="new-password"
            required
            minLength={MIN_PASSWORD_LENGTH}
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            className={fieldClass("confirm")}
            aria-invalid={problem?.field === "confirm"}
          />
        </label>
        <button
          type="submit"
          disabled={busy}
          className="px-3 py-1.5 rounded-lg bg-signal text-carbon text-xs font-bold hover:bg-[#d6f56e] disabled:opacity-60"
        >
          {busy ? "Changing..." : "Change password"}
        </button>
      </form>
      {problem && (
        <p role="alert" data-testid="change-password-problem" className="text-xs text-red-400 mt-3 mb-0">
          {problem.message}
        </p>
      )}
      {changed && (
        <p role="status" data-testid="change-password-done" className="text-xs text-signal mt-3 mb-0">
          {changed}
        </p>
      )}
    </div>
  );
}
