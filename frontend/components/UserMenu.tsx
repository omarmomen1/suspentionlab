"use client";
import { useState, useRef, useEffect } from "react";
import { useAuth } from "../contexts/AuthContext";
import Link from "next/link";
import { Settings, LogOut, CreditCard, Key, ChevronDown, ShieldCheck, Activity } from "lucide-react";
import { planDisplayName } from "../lib/planNames";

const PLAN_STYLES: Record<string, string> = {
  FREE:       "text-zinc-400 bg-[#1e1e1e]",
  PRO:        "text-signal bg-signal/10",
  TEAM:       "text-signal bg-black/30",
  ENTERPRISE: "text-signal bg-black/30",
};

interface UsageInfo {
  /** Which counter the API reported. A trial is refused on its own runs, not the month. */
  meter?: "trial" | "monthly";
  month: string;
  plan: string;
  sims_used: number;
  quota: number;
  remaining: number;
  utilization_pct: number;
  trial_status?: string;
  days_remaining?: number;
}

export default function UserMenu() {
  const { user, loading, logout, fetchWithAuth } = useAuth();
  const [open, setOpen]           = useState(false);
  const [usage, setUsage]         = useState<UsageInfo | null>(null);
  const ref                       = useRef<HTMLDivElement>(null);

  // Fetch simulation usage (Tier A4) whenever the menu opens.
  useEffect(() => {
    if (!open || !user) return;
    let cancelled = false;
    fetchWithAuth("/api/v1/usage")
      .then((res) => (res.ok ? res.json() : null))
      .then((data: UsageInfo | null) => { if (!cancelled) setUsage(data); })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [open, user, fetchWithAuth]);

  // Close on outside click or Escape key
  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const keyHandler = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", handler);
    document.addEventListener("keydown", keyHandler);
    return () => {
      document.removeEventListener("mousedown", handler);
      document.removeEventListener("keydown", keyHandler);
    };
  }, []);

  if (loading) {
    return <div className="w-7 h-7 rounded-full bg-[#252525] animate-pulse" suppressHydrationWarning />;
  }

  if (!user) {
    return (
      <div className="flex items-center gap-1.5 sm:gap-2">
        {/* The text was the whole hit area: 39x16 px on a phone, with no padding and no larger
            clickable ancestor. It keeps its look and gains a target a thumb can hit. */}
        <Link href="/auth/login"
          className="inline-flex min-h-[44px] items-center -my-2 text-xs text-gray-300 hover:text-white transition-colors font-medium">
          Sign In
        </Link>
        <Link href="/auth/register"
          className="inline-flex min-h-[44px] items-center px-3 -my-2 text-xs bg-signal text-carbon font-bold rounded-lg border border-signal
            hover:bg-[#d6f56e] transition-colors">
          Get Started
        </Link>
      </div>
    );
  }

  const initials = (user.name || user.email || "?")
    .split(" ").map((w) => w[0]).slice(0, 2).join("").toUpperCase();
  const planBadge = PLAN_STYLES[user.plan] ?? PLAN_STYLES.FREE;

  return (
    <div className="relative" ref={ref} suppressHydrationWarning>
      <button
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls="user-account-menu"
        aria-label="User account menu"
        className="flex items-center gap-1.5 hover:opacity-80 transition-opacity">
        <div className="w-7 h-7 rounded-full bg-signal/20 border border-signal/30
          flex items-center justify-center text-xs font-bold text-signal">
          {initials}
        </div>
        <ChevronDown size={11} className={`text-gray-400 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>

      {open && (
        <div
          id="user-account-menu"
          role="menu"
          className="absolute right-0 top-full mt-2 w-56 bg-[#0d0d0f] border border-[#252525]
            rounded-xl shadow-2xl overflow-hidden z-50">
          {/* User info */}
          <div className="px-4 py-3 border-b border-[#1e1e1e]">
            <p className="text-xs font-semibold text-white truncate">{user.name || user.email}</p>
            <p className="text-xs text-gray-400 truncate mt-0.5">{user.email}</p>
            <span className={`mt-1.5 inline-flex text-xs font-bold uppercase tracking-wider
              px-2 py-0.5 rounded-full ${planBadge}`}>
              {planDisplayName(user.plan)}
            </span>
          </div>

          {/* Simulation usage meter (Tier A4) */}
          {usage && (
            <div className="px-4 py-2.5 border-b border-[#1e1e1e]">
              <div className="flex items-center justify-between text-xs text-zinc-400 mb-1">
                <span>{usage.meter === "trial" ? "Trial runs used" : "Sims this month"}</span>
                {typeof usage.sims_used === "number" ? (
                  <span className={usage.remaining === 0 ? "text-red-400 font-bold" : "text-gray-400"}>
                    {usage.sims_used}/{usage.quota}
                  </span>
                ) : (
                  <span className="text-zinc-400">unavailable</span>
                )}
              </div>
              {typeof usage.sims_used !== "number" && (
                <p className="text-xs text-zinc-400">
                  {"Usage can't be read right now. Your limit hasn't changed."}
                </p>
              )}
              {typeof usage.sims_used === "number" && (
              <div className="h-1 rounded-full bg-[#252525] overflow-hidden" role="progressbar"
                aria-valuenow={Math.round(usage.utilization_pct)} aria-valuemin={0} aria-valuemax={100}
                aria-label={usage.meter === "trial" ? "Trial run budget usage" : "Monthly simulation quota usage"}>
                <div
                  className={`h-full rounded-full transition-all ${usage.utilization_pct >= 100 ? "bg-red-500" : usage.utilization_pct >= 80 ? "bg-signal" : "bg-signal"}`}
                  style={{ width: `${Math.min(100, usage.utilization_pct)}%` }}
                />
              </div>
              )}
              {typeof usage.sims_used === "number" && usage.remaining === 0 && (
                <Link href="/pricing" onClick={() => setOpen(false)}
                  className="block mt-1.5 text-xs text-signal hover:underline">
                  Quota reached — upgrade for more simulations →
                </Link>
              )}
            </div>
          )}

          {/* Menu items */}
          <div className="py-1">
            {[
              /* "My Profile" resolves to the settings page for signed-in users - never to sign-in */
              { href: "/settings",          icon: Settings,    label: "My Profile"     },
              { href: "/settings#billing",  icon: CreditCard,  label: "Billing & Plan" },
              { href: "/settings#api-keys", icon: Key,         label: "API Keys"       },
              { href: "/audit",             icon: ShieldCheck, label: "Audit Ledger"   },
              /* Site traffic is the owner's alone. The entry does not exist for any
                 other account, and the API refuses them even if they reach the URL. */
              ...(user.is_admin
                ? [{ href: "/admin/traffic", icon: Activity, label: "Traffic" }]
                : []),
            ].map((item) => {
              const Icon = item.icon;
              return (
                <Link key={item.href} href={item.href} onClick={() => setOpen(false)}
                  className="flex items-center gap-2.5 px-4 py-2 text-xs text-gray-400
                    hover:text-white hover:bg-[#161618] transition-colors">
                  <Icon size={13} /> {item.label}
                </Link>
              );
            })}
          </div>

          <div className="border-t border-[#1e1e1e] py-1">
            <button onClick={() => {
              // Signing out on a protected page left the reader on that page's URL with the
              // anonymous header over it. Sign-out ends with a sign-in page, not with the page the
              // session was needed for.
              logout();
              setOpen(false);
              // A full navigation rather than a client-side push: sign-out ends the session, so the
              // next page should not be rendered by the code that still holds its state. It also
              // keeps this component free of a router context it does not otherwise need.
              window.location.assign("/auth/login");
            }}
              className="w-full flex items-center gap-2.5 px-4 py-2 text-xs text-red-500
                hover:bg-red-950/20 transition-colors">
              <LogOut size={13} /> Sign Out
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
