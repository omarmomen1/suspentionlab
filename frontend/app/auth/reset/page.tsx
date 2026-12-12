"use client";

/**
 * The page the reset link lands on: /auth/reset?token=<jwt>.
 *
 * The backend has always mailed a link to this path and the page never existed, so every reset
 * ended on a 404 after the user had already been told an email was sent. It posts the token and
 * the new password to /api/v1/auth/reset-password, which consumes the token, revokes the user's
 * existing sessions and answers 400 for an invalid or already-used one.
 *
 * Same-origin: next.config.mjs rewrites /api/* to the backend, so no build-time variable is
 * needed for the browser to reach its own API.
 */
import React, { Suspense, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";

const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/+$/, "");
const MIN_PASSWORD = 12; // the backend's own floor (ResetPasswordRequest.new_password)

function ResetForm() {
  const params = useSearchParams();
  const token = params.get("token") || "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [message, setMessage] = useState("");
  const [isSuccess, setIsSuccess] = useState(false);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (password.length < MIN_PASSWORD) {
      setIsSuccess(false);
      setMessage(`Password must be at least ${MIN_PASSWORD} characters.`);
      return;
    }
    if (password !== confirm) {
      setIsSuccess(false);
      setMessage("The two passwords do not match.");
      return;
    }
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/v1/auth/reset-password`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token, new_password: password }),
      });
      const body = await res.json().catch(() => null);
      if (res.ok) {
        setIsSuccess(true);
        setMessage("Your password has been set. You can sign in with it now.");
        setPassword("");
        setConfirm("");
      } else {
        // One message for every refusal. The service distinguishes an invalid token from an
        // already-used one, and repeating that here would turn this page into the oracle the
        // endpoint stopped being. A token that never existed and one that expired read the same.
        setIsSuccess(false);
        setMessage("That reset link could not be used. Request a new one.");
      }
    } catch {
      setIsSuccess(false);
      setMessage("Could not reach the service. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  if (!token) {
    return (
      <div className="flex flex-col space-y-4 text-center">
        <h1 className="text-2xl font-bold text-white tracking-tight">Reset link is incomplete</h1>
        <p className="text-sm text-gray-400">
          This page needs the token from the reset email. Open the link in that email, or request a new one.
        </p>
        <Link href="/auth/forgot" className="text-signal text-sm font-semibold">
          Request a new reset link
        </Link>
      </div>
    );
  }

  return (
    <div className="flex flex-col space-y-6">
      <div className="text-center">
        <h1 className="text-2xl font-bold text-white tracking-tight">Set a new password</h1>
        <p className="text-sm text-gray-400 mt-2">
          Signing in anywhere else will be signed out once this is set.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="flex flex-col space-y-4">
        <label className="flex flex-col space-y-1 text-sm text-gray-300">
          New password
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="new-password"
            minLength={MIN_PASSWORD}
            required
            className="rounded-lg bg-white/5 border border-white/10 px-3 py-2 text-white"
          />
        </label>
        <label className="flex flex-col space-y-1 text-sm text-gray-300">
          Confirm new password
          <input
            type="password"
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            autoComplete="new-password"
            minLength={MIN_PASSWORD}
            required
            className="rounded-lg bg-white/5 border border-white/10 px-3 py-2 text-white"
          />
        </label>
        <button
          type="submit"
          disabled={loading}
          className="rounded-lg bg-signal px-4 py-2 font-bold text-black disabled:opacity-50"
        >
          {loading ? "Setting password..." : "Set password"}
        </button>
      </form>

      {message && (
        <p className={`text-sm text-center ${isSuccess ? "text-emerald-400" : "text-red-400"}`}>{message}</p>
      )}

      {isSuccess && (
        <Link href="/auth/login" className="text-signal text-sm font-semibold text-center">
          Go to sign in
        </Link>
      )}
    </div>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense fallback={<div className="text-sm text-gray-400">Loading...</div>}>
      <ResetForm />
    </Suspense>
  );
}
