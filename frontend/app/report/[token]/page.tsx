import type { Metadata } from "next";
import { notFound } from "next/navigation";
import ReportClient from "./ReportClient";
import ReportShell from "./ReportShell";

// One route, two build shapes (docs/hosting-single-service.md).
//
// standalone (the current two-service deployment): the token is resolved on the
// server, the page renders with the report and its OG metadata, and an unknown
// token 404s. Unchanged.
//
// export (NEXT_OUTPUT=export, the single-service deployment): there is no server,
// so this route is emitted once and the static host serves that one file for every
// /report/<token>. The shell reads the token from the URL and asks the API for it.
const EXPORT = process.env.NEXT_OUTPUT === "export";

const RAW_API_BASE = (process.env.BACKEND_URL || "http://127.0.0.1:8000/api/v1").replace(/\/+$/, "");
const API_BASE = RAW_API_BASE.endsWith("/api/v1") ? RAW_API_BASE : `${RAW_API_BASE}/api/v1`;

async function getReport(token: string) {
  try {
    const resp = await fetch(`${API_BASE}/reports/${token}`, {
      next: { revalidate: 60 },
    });
    if (!resp.ok) return null;
    return resp.json();
  } catch {
    return null;
  }
}

// Export builds emit exactly one file for this route; every share link lands on it.
export async function generateStaticParams() {
  return EXPORT ? [{ token: "_" }] : [];
}

// Next 15: route params are a Promise.
export async function generateMetadata({ params }: { params: Promise<{ token: string }> }): Promise<Metadata> {
  if (EXPORT) {
    // No server, so no per-report title or OG image: the token is only known in the
    // browser. Share links preview the static card instead (see ReportShell, which
    // sets the real title once the report loads).
    return {
      title: "Suspension report — SuspensionLab",
      description: "Professional suspension simulation by SuspensionLab",
      openGraph: {
        title: "Suspension report — SuspensionLab",
        description: "Professional suspension simulation by SuspensionLab",
        siteName: "SuspensionLab",
        images: ["/og/report-fallback.png"],
      },
    };
  }
  const { token } = await params;
  const report = await getReport(token);
  if (!report) return { title: "Report Not Found — SuspensionLab" };
  return {
    title: `${report.title} — SuspensionLab`,
    description: `Suspension simulation analysis. Views: ${report.view_count}`,
    openGraph: {
      title: report.title,
      description: "Professional suspension simulation by SuspensionLab",
      siteName: "SuspensionLab",
      images: [`/api/og?token=${report.token}`],
    },
  };
}

export default async function ReportPage({ params }: { params: Promise<{ token: string }> }) {
  if (EXPORT) return <ReportShell />;
  const { token } = await params;
  const report = await getReport(token);
  if (!report) return notFound();
  return <ReportClient report={report} />;
}
