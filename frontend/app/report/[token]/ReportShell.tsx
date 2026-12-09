"use client";

// Client-side stand-in for the server render in page.tsx, used only in export
// builds (NEXT_OUTPUT=export). The static host serves this one file for every
// /report/<token>, so the token comes from the URL and the report from the API.
//
// What the server render did and this does not: the title and OG tags are fixed at
// build time for share previews, and a missing report is reported after the fetch
// instead of as an HTTP 404. The page itself is identical.

import { useEffect, useState } from "react";
import Link from "next/link";
import ReportClient, { type ReportData } from "./ReportClient";

type State =
  | { kind: "loading" }
  | { kind: "ready"; report: ReportData }
  | { kind: "missing" };

export default function ReportShell() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    const token = window.location.pathname.split("/").filter(Boolean).pop() ?? "";
    if (!token) {
      setState({ kind: "missing" });
      return;
    }
    const controller = new AbortController();
    fetch(`/api/v1/reports/${encodeURIComponent(token)}`, {
      signal: controller.signal,
      credentials: "include",
    })
      .then((resp) => (resp.ok ? resp.json() : Promise.reject(new Error(`HTTP ${resp.status}`))))
      .then((report: ReportData) => {
        document.title = `${report.title} — SuspensionLab`;
        setState({ kind: "ready", report });
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        console.warn("[report] could not load report", err);
        setState({ kind: "missing" });
      });
    return () => controller.abort();
  }, []);

  if (state.kind === "loading") {
    return (
      <main className="mx-auto flex min-h-[60vh] max-w-3xl items-center justify-center px-6">
        <p className="text-sm text-muted-foreground">Loading report…</p>
      </main>
    );
  }

  if (state.kind === "missing") {
    return (
      <main className="mx-auto flex min-h-[60vh] max-w-3xl flex-col items-center justify-center gap-4 px-6 text-center">
        <h1 className="text-2xl font-semibold">Report not found</h1>
        <p className="text-sm text-muted-foreground">
          This link is wrong, the report was deleted, or you are signed out.
        </p>
        <Link className="text-sm underline" href="/auth/login">
          Sign in
        </Link>
      </main>
    );
  }

  return <ReportClient report={state.report} />;
}
