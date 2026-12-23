"use client";

import { useCallback, useEffect, useState } from "react";
import { TriangleAlert } from "lucide-react";

type Probe = {
  state: "checking" | "operational" | "degraded" | "down";
  latencyMs: number | null;
  checkedAt: string | null;
  detail: string;
};

const SLO = [
  ["P1 — platform unavailable or solves failing for all users", "First response 2 business hours", "Workaround or rollback within 1 business day"],
  ["P2 — one workflow broken (exports, reports)", "First response 1 business day", "Fix or documented workaround within 3 business days"],
  ["P3 — question, cosmetic defect, feature request", "First response 2 business days", "Tracked; no committed date"],
];

const SUPPORT_HOURS = "Monday–Friday, 09:00–18:00 EET, excluding public holidays. Email is the supported channel: omarmomen685@gmail.com";

export default function StatusPage() {
  const [probe, setProbe] = useState<Probe>({ state: "checking", latencyMs: null, checkedAt: null, detail: "Checking the solving service…" });

  const check = useCallback(async () => {
    const base = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/$/, "");
    const started = performance.now();
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 8000);
    try {
      const res = await fetch(`${base}/health`, { signal: controller.signal, cache: "no-store" });
      const latencyMs = Math.round(performance.now() - started);
      const body = await res.json().catch(() => ({}));
      const reported = typeof body?.status === "string" ? body.status : res.ok ? "ok" : "error";
      setProbe({
        state: res.ok ? (latencyMs > 2500 ? "degraded" : "operational") : "down",
        latencyMs,
        checkedAt: new Date().toISOString(),
        detail: res.ok
          ? `API answered ${reported} in ${latencyMs} ms${latencyMs > 2500 ? " — slower than the 2.5 s target" : ""}.`
          : `API answered HTTP ${res.status}. Solves may fail until this clears.`,
      });
    } catch (err: any) {
      setProbe({
        state: "down",
        latencyMs: null,
        checkedAt: new Date().toISOString(),
        detail:
          err?.name === "AbortError"
            ? "No answer within 8 s. Treat the API as unavailable."
            : `Could not reach the API (${err?.message || "network error"}).`,
      });
    } finally {
      clearTimeout(timer);
    }
  }, []);

  useEffect(() => {
    void check();
    const interval = setInterval(() => void check(), 60000);
    return () => clearInterval(interval);
  }, [check]);

  const tone =
    probe.state === "operational"
      ? "border-signal/40 bg-carbon text-signal"
      : probe.state === "degraded"
        ? "border-white/30 bg-white/[0.04] text-gray-100"
        : probe.state === "down"
          ? "border-rose-500/40 bg-rose-950/25 text-rose-200"
          : "border-white/10 bg-white/[0.03] text-gray-300";

  const label =
    probe.state === "operational" ? "Operational" : probe.state === "degraded" ? "Degraded" : probe.state === "down" ? "Unavailable" : "Checking";

  return (
    <div className="min-h-full bg-black pt-[44px]">
      <div className="max-w-3xl mx-auto px-6 py-20 text-gray-300">
        <h1 className="text-4xl font-bold text-white mb-2">Service Status</h1>
        <p className="text-sm text-zinc-400 mb-10">
          This page probes the API from your browser every 60 s. It reports what this browser can see right now, not a
          historical uptime figure we cannot substantiate.
        </p>

        <div className={`rounded-xl border p-5 mb-10 ${tone}`} role="status" aria-live="polite">
          <div className="flex items-center justify-between gap-3 flex-wrap">
            <span className="text-lg font-bold flex items-center gap-2">
              {(probe.state === "degraded" || probe.state === "down") && <TriangleAlert size={18} aria-hidden="true" />}
              {probe.state === "degraded" ? "Warning: Degraded" : label}
            </span>
            <button
              type="button"
              onClick={() => void check()}
              className="px-3 py-1.5 rounded-lg border border-current/30 text-xs font-semibold hover:opacity-80 transition-opacity"
            >
              Check now
            </button>
          </div>
          <p className="text-sm mt-2 leading-relaxed">{probe.detail}</p>
          <p className="text-xs mt-1 font-mono opacity-60">Endpoint: /health</p>
          {probe.checkedAt && (
            <p className="text-xs mt-2 opacity-80 font-mono">Last checked {new Date(probe.checkedAt).toLocaleString()}</p>
          )}
        </div>

        <section className="mb-12">
          <h2 className="text-lg font-semibold text-white mb-3">Support policy and response targets</h2>
          <p className="text-sm leading-relaxed mb-4">
            {SUPPORT_HOURS}. These are targets we hold ourselves to, not contractual guarantees on self-serve tiers.
          </p>
          <div className="overflow-x-auto rounded-xl border border-white/[0.08]">
            <table className="w-full text-sm">
              <thead className="bg-white/[0.03] text-left text-xs uppercase tracking-wider text-zinc-300">
                <tr>
                  <th className="px-4 py-3">Severity</th>
                  <th className="px-4 py-3">First response</th>
                  <th className="px-4 py-3">Resolution target</th>
                </tr>
              </thead>
              <tbody>
                {SLO.map((row) => (
                  <tr key={row[0]} className="border-t border-white/[0.06] align-top">
                    <td className="px-4 py-3">{row[0]}</td>
                    <td className="px-4 py-3 whitespace-nowrap">{row[1]}</td>
                    <td className="px-4 py-3">{row[2]}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <p className="text-sm text-gray-400">
          Escalate a P1 by replying to your support thread with the run id. Security reports go to{" "}
          <a className="text-signal hover:underline" href="mailto:omarmomen685@gmail.com">omarmomen685@gmail.com</a>{" "}
          and are handled under the <a className="text-signal hover:underline" href="/legal/security">security policy</a>.
        </p>
      </div>
    </div>
  );
}
