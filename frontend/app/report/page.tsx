"use client";
/**
 * /report?token=<token> - the engineering sign-off report, rendered client-side.
 *
 * Why this is a query parameter and not /report/<token> any more: the studio is
 * built as a static export (Render static site, no instance hours), and a static
 * export cannot render a dynamic segment for a token it has never seen.
 *
 * The shared link he sends is still /report/<token>. That path is served by the
 * API's preview route (GET /api/v1/reports/<token>/preview), which answers a
 * crawler with the report's real title and OpenGraph image and sends a browser
 * on to this page with the token in the query string.
 */
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import ReportClient, { type ReportData } from "./ReportClient";

type State = "loading" | "missing" | "error" | "ready";

function ReportLoader() {
  const search = useSearchParams();
  // A shared link is /report/<token>, which the API preview route serves with
  // this token written into the document, so the address bar keeps its shape.
  // The query form is what the app's own "open report" navigation uses.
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

export default function ReportPage() {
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
