"use client";

/**
 * /admin/traffic — page arrivals, owner only.
 *
 * Two rules shape this page:
 *  1. It counts a real arrival at a page, not an API call and not a crawler.
 *  2. Every number says what it is. There is no "unique visitors" figure,
 *     because nothing in this app can measure one: no cookie is set and the
 *     only address our servers see is Render's proxy.
 *
 * The API enforces the gate (403 for every account that is not the global
 * admin). This page hides itself as well, so a signed-in customer who guesses
 * the URL sees nothing that tells them the page exists.
 */

import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../../contexts/AuthContext";

interface CountRow { label: string; views: number }
interface DailyRow { day: string; views: number; sessions: number }

interface TrafficSummary {
  window_days: number;
  generated_at: string;
  views: number;
  sessions: number;
  bot_views_excluded: number;
  first_recorded_at: string | null;
  by_day: DailyRow[];
  top_pages: CountRow[];
  top_sources: CountRow[];
  counts: string[];
  does_not_count: string[];
}

const WINDOWS = [7, 14, 30] as const;

function formatDay(day: string): string {
  const parsed = new Date(`${day}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime())) return day;
  return parsed.toLocaleDateString(undefined, { month: "short", day: "numeric", timeZone: "UTC" });
}

function Stat({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="border border-hairline bg-panel p-4">
      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-gray-400">{label}</p>
      <p className="mt-2 font-mono text-3xl text-gray-100">{value}</p>
      <p className="mt-2 text-xs leading-relaxed text-gray-400">{note}</p>
    </div>
  );
}

export default function AdminTrafficPage() {
  const { user, loading, fetchWithAuth } = useAuth();
  const [days, setDays] = useState<number>(7);
  const [summary, setSummary] = useState<TrafficSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const isAdmin = Boolean(user?.is_admin);

  const load = useCallback(async (windowDays: number) => {
    setBusy(true);
    setError(null);
    try {
      const res = await fetchWithAuth(`/api/v1/admin/traffic/summary?days=${windowDays}`);
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        const detail = body && typeof body.detail === "string" ? body.detail : `the API answered ${res.status}`;
        throw new Error(detail);
      }
      setSummary((await res.json()) as TrafficSummary);
    } catch (err) {
      setSummary(null);
      setError(err instanceof Error ? err.message : "the API did not answer");
    } finally {
      setBusy(false);
    }
  }, [fetchWithAuth]);

  useEffect(() => {
    if (!isAdmin) return;
    void load(days);
  }, [isAdmin, days, load]);

  if (loading) {
    return <div className="p-8 text-sm text-gray-400">Checking your session…</div>;
  }

  if (!user) {
    return (
      <div className="mx-auto max-w-3xl p-8">
        <h1 className="text-xl font-semibold text-gray-100">Traffic</h1>
        <p className="mt-3 text-sm text-gray-400">Sign in to view this page.</p>
      </div>
    );
  }

  if (!isAdmin) {
    return (
      <div className="mx-auto max-w-3xl p-8">
        <h1 className="text-xl font-semibold text-gray-100">Not found</h1>
        <p className="mt-3 text-sm text-gray-400">There is no page at this address.</p>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6 md:p-8">
      <header className="space-y-2">
        <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-signal">Owner only</p>
        <h1 className="text-2xl font-semibold text-gray-100">Traffic</h1>
        <p className="max-w-3xl text-sm leading-relaxed text-gray-400">
          Arrivals at pages in this app, reported by the pages themselves. A count of arrivals, not of people.
          Everything this page does and does not measure is listed below it, and the list is the honest one.
        </p>
      </header>

      <div className="flex flex-wrap items-center gap-2">
        {WINDOWS.map((w) => (
          <button
            key={w}
            type="button"
            onClick={() => setDays(w)}
            className={`border px-3 py-1.5 text-xs font-semibold uppercase tracking-[0.12em] transition-colors ${
              days === w
                ? "border-signal bg-signal/10 text-signal"
                : "border-hairline bg-panel text-gray-400 hover:text-gray-200"
            }`}
          >
            Last {w} days
          </button>
        ))}
        {busy ? <span className="text-xs text-gray-500">Reading…</span> : null}
      </div>

      {error ? (
        <div className="border border-red-900/60 bg-red-950/20 p-4 text-sm text-red-300">
          Could not read the traffic record: {error}. Nothing is shown rather than a number that might be stale.
        </div>
      ) : null}

      {summary ? (
        <>
          {summary.views === 0 ? (
            <div className="border border-hairline bg-panel p-4 text-sm leading-relaxed text-gray-300">
              No arrivals recorded in this window.
              {summary.first_recorded_at
                ? ` The record starts at ${new Date(summary.first_recorded_at).toLocaleString()}.`
                : " The record starts with the first deploy that carried this counter, so an empty window before that date means nothing was recorded, not that nobody visited."}
            </div>
          ) : null}

          <div className="grid gap-4 md:grid-cols-3">
            <Stat
              label="Page views"
              value={summary.views.toLocaleString()}
              note="One arrival at a page, after that page loaded. Three pages read by one person is three views."
            />
            <Stat
              label="Sessions (tabs)"
              value={summary.sessions.toLocaleString()}
              note="Pages one tab opened, grouped by a random id kept in sessionStorage and stored only as a daily hash. Two tabs are two sessions."
            />
            <Stat
              label="Crawler arrivals excluded"
              value={summary.bot_views_excluded.toLocaleString()}
              note="Requests whose user agent looked like a crawler, unfurler or headless browser. Left out of every number on this page, and shown here rather than hidden."
            />
          </div>

          <section className="border border-hairline bg-panel">
            <h2 className="border-b border-hairline px-4 py-3 text-sm font-semibold text-gray-200">By day</h2>
            <table className="w-full text-left text-sm">
              <thead className="text-[11px] uppercase tracking-[0.14em] text-gray-500">
                <tr>
                  <th className="px-4 py-2 font-medium">Day (UTC)</th>
                  <th className="px-4 py-2 font-medium">Views</th>
                  <th className="px-4 py-2 font-medium">Sessions</th>
                </tr>
              </thead>
              <tbody className="text-gray-300">
                {summary.by_day.length === 0 ? (
                  <tr>
                    <td colSpan={3} className="px-4 py-3 text-gray-500">Nothing recorded in this window.</td>
                  </tr>
                ) : (
                  summary.by_day.map((row) => (
                    <tr key={row.day} className="border-t border-hairline">
                      <td className="px-4 py-2">{formatDay(row.day)}</td>
                      <td className="px-4 py-2 font-mono">{row.views}</td>
                      <td className="px-4 py-2 font-mono">{row.sessions}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </section>

          <div className="grid gap-4 md:grid-cols-2">
            <section className="border border-hairline bg-panel">
              <h2 className="border-b border-hairline px-4 py-3 text-sm font-semibold text-gray-200">Top pages</h2>
              <ul className="divide-y divide-hairline text-sm">
                {summary.top_pages.length === 0 ? (
                  <li className="px-4 py-3 text-gray-500">Nothing recorded in this window.</li>
                ) : (
                  summary.top_pages.map((row) => (
                    <li key={row.label} className="flex items-center justify-between gap-3 px-4 py-2">
                      <span className="truncate font-mono text-xs text-gray-300">{row.label}</span>
                      <span className="font-mono text-gray-200">{row.views}</span>
                    </li>
                  ))
                )}
              </ul>
            </section>

            <section className="border border-hairline bg-panel">
              <h2 className="border-b border-hairline px-4 py-3 text-sm font-semibold text-gray-200">Top sources</h2>
              <ul className="divide-y divide-hairline text-sm">
                {summary.top_sources.length === 0 ? (
                  <li className="px-4 py-3 text-gray-500">Nothing recorded in this window.</li>
                ) : (
                  summary.top_sources.map((row) => (
                    <li key={row.label} className="flex items-center justify-between gap-3 px-4 py-2">
                      <span className="truncate font-mono text-xs text-gray-300">{row.label}</span>
                      <span className="font-mono text-gray-200">{row.views}</span>
                    </li>
                  ))
                )}
              </ul>
              <p className="border-t border-hairline px-4 py-3 text-xs leading-relaxed text-gray-400">
                A source is the <span className="font-mono">?ref=</span> tag carried by the link somebody followed.
                Our stack captures no referrer header, so an untagged arrival reads as (no tag) no matter where it
                came from.
              </p>
            </section>
          </div>

          <section className="border border-hairline bg-panel">
            <h2 className="border-b border-hairline px-4 py-3 text-sm font-semibold text-gray-200">
              What this page counts, and what it does not
            </h2>
            <div className="grid gap-6 p-4 md:grid-cols-2">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-signal">Counted</p>
                <ul className="mt-2 space-y-2 text-sm leading-relaxed text-gray-300">
                  {summary.counts.map((line) => (
                    <li key={line} className="flex gap-2">
                      <span aria-hidden="true" className="mt-1 text-signal">·</span>
                      <span>{line}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-amber-400">Not counted</p>
                <ul className="mt-2 space-y-2 text-sm leading-relaxed text-gray-300">
                  {summary.does_not_count.map((line) => (
                    <li key={line} className="flex gap-2">
                      <span aria-hidden="true" className="mt-1 text-amber-400">·</span>
                      <span>{line}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
            <p className="border-t border-hairline px-4 py-3 text-xs leading-relaxed text-gray-500">
              No address is stored on this page&apos;s record, so the proxy-address defect that affects the audit log
              does not reach these numbers. The telemetry page is not counted at all: its argument is that the
              uploaded file never leaves the browser.
              {summary.first_recorded_at
                ? ` Oldest row in this window: ${new Date(summary.first_recorded_at).toLocaleString()}.`
                : ""}
            </p>
          </section>
        </>
      ) : null}
    </div>
  );
}
