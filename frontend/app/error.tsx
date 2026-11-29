"use client";

import { useEffect } from "react";

/**
 * Global error boundary (P1-SEC-04): never render raw error.message to the
 * user — it can leak backend stack traces, connection strings, or internal
 * API paths. The full error goes to the console (and Sentry when wired);
 * the user sees a generic message plus the digest for support correlation.
 */
export default function ErrorBoundary({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error(error);
    // Reporting to an external service is not wired, so the page makes no claim that anyone was notified.
  }, [error]);

  return (
    <div role="alert" className="flex flex-col items-center justify-center min-h-screen p-4 text-center">
      <h1 className="text-2xl font-bold mb-4 text-white">Something went wrong</h1>
      <p className="text-zinc-400 mb-2 max-w-md">
        An unexpected error stopped this page. Try again, and if it keeps happening quote the reference below.
      </p>
      {process.env.NODE_ENV !== "production" && error?.message && (
        <div className="max-w-xl my-3 px-3 py-2 rounded-lg bg-zinc-900/90 border border-red-500/30 text-red-300 font-mono text-xs text-left overflow-x-auto shadow-inner">
          <span className="text-red-400 font-bold block mb-0.5">Diagnostic Error:</span>
          <span className="break-words select-all">{error.message}</span>
        </div>
      )}
      {error?.digest && (
        <p className="text-xs font-mono text-zinc-400 mb-4">
          Error reference: {error.digest}
        </p>
      )}
      <button
        onClick={() => reset()}
        className="px-4 py-2 rounded-lg bg-signal text-carbon font-bold text-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-white"
      >
        Try again
      </button>
    </div>
  );
}
