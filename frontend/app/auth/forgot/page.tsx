"use client";

import React, { useState } from "react";
import Link from "next/link";

// Same-origin: next.config.mjs rewrites /api/* to the backend, so the browser never needs a
// build-time variable to find its own API. The old fallback posted to localhost in production.
const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/+$/, "");

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [isSuccess, setIsSuccess] = useState(false);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim()) return;
    
    setLoading(true);
    try {
      // FIXED: Send email in POST request body, not as URL query parameter.
      // Query params leak into server logs, browser history, and proxy/CDN logs as PII.
      const res = await fetch(`${API_BASE}/api/v1/auth/forgot-password`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim() }),
      });
      if (res.ok) {
        setIsSuccess(true);
        setMessage("If an account with that email exists, a reset link has been sent.");
      } else {
        // Say what the service said. A refusal because mail is not configured is not a network
        // problem and the user cannot act on "an error occurred".
        const body = await res.json().catch(() => null);
        setIsSuccess(false);
        setMessage(
          typeof body?.detail === "string" && body.detail
            ? body.detail
            : "An error occurred. Please try again later."
        );
      }
    } catch {
      setIsSuccess(false);
      setMessage("A network error occurred. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex flex-col space-y-6">
      <div className="text-center">
        <h1 className="text-2xl font-bold text-white tracking-tight">Reset Password</h1>
        <p className="text-sm text-zinc-400 mt-2">
          Enter your email and we&apos;ll send you a reset link.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        {message && (
          <div
            role="alert"
            aria-live="polite"
            className={`p-3 border rounded-md text-sm text-center ${
              isSuccess
                ? "bg-emerald-900/30 border-emerald-700/40 text-emerald-300"
                : "bg-red-900/30 border-red-700/40 text-red-300"
            }`}
          >
            {message}
          </div>
        )}
        <div className="space-y-2">
          <label htmlFor="email" className="text-sm font-medium text-zinc-300">
            Email address
          </label>
          <input
            id="email"
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="w-full bg-zinc-900 border border-zinc-700 rounded-md px-3 py-2 text-sm text-white placeholder:text-zinc-400 focus:outline-none focus:ring-1 focus:ring-ansys-gold"
            placeholder="name@example.com"
          />
        </div>

        <button
          type="submit"
          disabled={loading}
          className="w-full flex justify-center py-2 px-4 border border-signal rounded-md shadow-sm text-sm font-bold text-carbon bg-signal hover:brightness-110 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-signal focus:ring-offset-zinc-900 disabled:opacity-50 transition-colors"
        >
          {loading ? "Sending..." : "Send Reset Link"}
        </button>
      </form>

      <div className="text-center text-sm">
        <span className="text-zinc-400">Remembered your password? </span>
        <Link href="/auth/login" className="text-ansys-gold hover:text-signal transition-colors font-medium">
          Sign in
        </Link>
      </div>
    </div>
  );
}
