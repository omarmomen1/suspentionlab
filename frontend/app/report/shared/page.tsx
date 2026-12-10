"use client";
/**
 * /report/shared - the report a shared /report/<token> link opens.
 *
 * A static export cannot render a dynamic segment for a token it has never seen,
 * so the token is not in this route's path. It arrives one of two ways:
 *
 * - window.__SL_REPORT_TOKEN__, written into the document by the API preview
 *   route (GET /api/v1/reports/<token>/preview) that /report/<token> rewrites to.
 *   That is the shared-link path, and it is why the address bar keeps reading
 *   /report/<token>.
 * - the ?token= query, which is what the app's own navigation uses.
 *
 * The title and OpenGraph tags on a shared link come from the same preview route
 * reading the database, not from this component: a static page cannot vary its
 * head per request.
 */
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import ReportClient, { type ReportData } from "../ReportClient";

type State = "loading" | "missing" | "error" | "ready";

function ReportLoader() {
  const search = useSearchParams();
  const injected =
    typeof window !== "undefined"
      ? (window as unknown as { __SL_REPORT_TOKEN__?: string }).__SL_REPORT_TOKEN__
      : undefined;
  const token = injected || search.get("token") || "";
  const [report, setReport] = useState<ReportData | null>(null);
  const [state, setState] = useState<State>("loading");

  useEffect(() => {
    if (!token) {
      setState("missing");
      return;
    }
    let cancelled = false;
    setState("loading");
    (async () => {
      try {
        const res = await fetch(`/api/v1/reports/${encodeURIComponent(token)}`, {
          credentials: "include",
        });
        if (cancelled) return;
        if (res.status === 404) {
          setState("missing");
          return;
        }
        if (!res.ok) {
          setState("error");
          return;
        }
        const data = (await res.json()) as ReportData;
        if (cancelled) return;
        setReport(data);
        setState("ready");
      } catch {
        if (!cancelled) setState("error");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [token]);

  if (state === "ready" && report) return <ReportClient report={report} />;

  const message =
    state === "missing"
      ? "Report Not Found"
      : state === "error"
        ? "This report could not be loaded. Check your connection and reload."
        : "Loading report…";

  return (
    <main style={{ maxWidth: 640, margin: "18vh auto", padding: "0 24px", textAlign: "center" }}>
      <h1 style={{ fontSize: 22, marginBottom: 12 }}>{message}</h1>
      {state === "missing" && (
        <p style={{ opacity: 0.7 }}>
          The link may be incomplete, or the report may have been removed.
        </p>
      )}
    </main>
  );
}

export default function SharedReportPage() {
  return (
    <Suspense
      fallback={
        <main style={{ maxWidth: 640, margin: "18vh auto", padding: "0 24px", textAlign: "center" }}>
          <h1 style={{ fontSize: 22 }}>Loading report…</h1>
        </main>
      }
    >
      <ReportLoader />
    </Suspense>
  );
}
