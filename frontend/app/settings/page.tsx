"use client";
import { useState, useEffect } from "react";
import { useAuth } from "../../contexts/AuthContext";
import Link from "next/link";
import {
  User, CreditCard, Key, Shield, ExternalLink, Copy, CheckCircle2,
  Trash2, Plus, Loader2, Users, Building2, Laptop, Smartphone, Globe, RefreshCw
} from "lucide-react";
import { EnterpriseApi, UserSession } from "../../lib/api_client";
import StudioShell from "../../components/studio/StudioShell";
import type { CockpitNumber } from "../../components/studio/StudioShell";
import StudioCard from "../../components/studio/StudioCard";
import PanelChips from "../../components/studio/PanelChips";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { panelVisibility } from "../../components/studio/viewMode";
import VerdictRail from "../../components/v2/VerdictRail";
import { SETTINGS_INVENTORY, SETTINGS_PANELS } from "./inventory";
import { PRICING_PATH, resolvePurchaseLink } from "../../lib/gumroadLinks";

const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/+$/, "");

const PLAN_BADGES: Record<string, { label: string; color: string }> = {
  FREE:       { label: "Free Sandbox", color: "text-gray-400 bg-[#1e1e1e]"          },
  TRIAL:      { label: "Evaluation", color: "text-signal bg-signal/10"      },
  PRO:        { label: "Pro Engineer ($79/mo)", color: "text-signal bg-signal/10" },
  ENTERPRISE: { label: "Team Pass ($499 per seat/yr)", color: "text-signal bg-signal/20" },
};

import { type LucideIcon } from "lucide-react";
import TeamSettings from "../../components/TeamSettings";
import WebhooksCard from "../../components/WebhooksCard";
import ChangePasswordCard from "../../components/ChangePasswordCard";
import { Zap } from "lucide-react";

function SectionCard({ title, icon: Icon, children }: {
  title: string; icon: LucideIcon; children: React.ReactNode;
}) {
  return (
    <div className="bg-[#111113] border border-line-soft rounded-2xl overflow-hidden">
      <div className="flex items-center gap-2.5 px-6 py-4 border-b border-line-soft">
        <Icon size={15} className="text-signal" />
        <h2 className="text-sm font-semibold text-white">{title}</h2>
      </div>
      <div className="p-6">{children}</div>
    </div>
  );
}

interface ApiKey { id: string; name: string; key_prefix: string; created_at: string; last_used: string | null; }

/**
 * Shown while the session is still resolving. Without this the Account tab renders
 * the anonymous fallbacks ("—", "Free Sandbox") on first paint, so a Pro user briefly
 * sees the wrong plan on their own account page before /auth/me answers.
 */
function ProfileSkeleton() {
  return (
    <div className="space-y-4 animate-pulse" data-testid="settings-profile-skeleton" aria-busy="true">
      <div>
        <p className="text-xs text-zinc-400 mb-0.5">Name</p>
        <div className="h-4 w-40 rounded bg-[#1e1e1e]" />
      </div>
      <div>
        <p className="text-xs text-zinc-400 mb-0.5">Email</p>
        <div className="h-4 w-56 rounded bg-[#1e1e1e]" />
      </div>
      <div>
        <p className="text-xs text-zinc-400 mb-0.5">Current Plan</p>
        <div className="h-4 w-28 rounded-full bg-[#1e1e1e]" />
      </div>
    </div>
  );
}

export default function SettingsPage() {
  const { user, loading, logout, fetchWithAuth, refreshSession } = useAuth();
  const [activeTab, setActiveTab]    = useState<"account" | "billing" | "api-keys" | "webhooks" | "team" | "security" | "enterprise">("account");
  // Fail closed. This used to fall back to a hard-coded store URL, so an empty
  // NEXT_PUBLIC_GUMROAD_PRO_URL shipped a guessed listing to buyers. Now the CTA
  // renders a checkout only when the configured product is one the API can honour
  // for a Pro purchase; otherwise it sends them to /pricing.
  const gumroadProUrl = resolvePurchaseLink("pro", process.env.NEXT_PUBLIC_GUMROAD_PRO_URL);
  const gumroadProIsCheckout = gumroadProUrl !== PRICING_PATH;
  const [appOrigin, setAppOrigin]    = useState<string>(
    process.env.NEXT_PUBLIC_APP_URL || "https://suspensionlab.io"
  );

  useEffect(() => {
    if (typeof window !== "undefined" && window.location.origin) {
      setAppOrigin(process.env.NEXT_PUBLIC_APP_URL || window.location.origin);
    }
  }, []);

  const [apiKeys,   setApiKeys]      = useState<ApiKey[]>([]);
  const [newKeyName, setNewKeyName]  = useState("");
  const [newKeyValue, setNewKeyValue] = useState<string | null>(null);
  const [copied,    setCopied]       = useState(false);
  const [loadingKeys, setLoadingKeys] = useState(false);
  const [creatingKey, setCreatingKey] = useState(false);

  // Active Sessions State
  const [sessions, setSessions] = useState<UserSession[]>([]);
  const [loadingSessions, setLoadingSessions] = useState(false);
  const [revokingJti, setRevokingJti] = useState<string | null>(null);

  // Enterprise SCIM State
  const [scimStatus, setScimStatus] = useState<any>(null);
  const [keysLoaded, setKeysLoaded] = useState(false);
  const [sessionsLoaded, setSessionsLoaded] = useState(false);

  const plan    = user?.plan ?? "FREE";
  const badge   = PLAN_BADGES[plan] ?? { label: "Unknown", color: "text-zinc-400 bg-[#1e1e1e]" };
  const canKeys = plan !== "FREE";
  const isEnterprise = plan === "ENTERPRISE" || user?.user_id === "admin-001";

  useEffect(() => {
    if (typeof window === "undefined") return;
    const syncTabFromHash = () => {
      const hash = window.location.hash.replace(/^#/, "");
      if (
        hash === "account" ||
        hash === "billing" ||
        hash === "api-keys" ||
        hash === "webhooks" ||
        hash === "team" ||
        hash === "security" ||
        hash === "enterprise"
      ) {
        setActiveTab(hash);
      }
    };
    syncTabFromHash();
    window.addEventListener("hashchange", syncTabFromHash);
    return () => window.removeEventListener("hashchange", syncTabFromHash);
  }, []);

  // Fetch API keys when tab opens
  useEffect(() => {
    if (!canKeys || loading) return;
    setTimeout(() => {
      setLoadingKeys(true);
      fetchWithAuth("/api/v1/api-keys/")
        .then((r) => r.json())
        .then((d) => {
          if (Array.isArray(d)) {
            setApiKeys(d);
            setKeysLoaded(true);
          }
        })
        .catch((e) => console.error("Failed to load API keys", e))
        .finally(() => setLoadingKeys(false));
    }, 0);
  }, [canKeys, loading]); // eslint-disable-line react-hooks/exhaustive-deps

  const loadSessions = async () => {
    setLoadingSessions(true);
    try {
      const res = await EnterpriseApi.getActiveSessions();
      setSessions(res.sessions || []);
      setSessionsLoaded(true);
    } catch (e) {
      console.error("Failed to load sessions", e);
    } finally {
      setLoadingSessions(false);
    }
  };

  // "Sign out of all sessions" must revoke the OTHER sessions server-side before it
  // clears this browser. Calling logout() alone only clears this jar: every other
  // session stayed valid and the count grew on the next sign-in (live finding F27).
  const signOutEverywhere = async () => {
    try {
      await EnterpriseApi.revokeAllOtherSessions();
    } catch (err) {
      console.error("Revoke all sessions error", err);
    }
    logout();
  };

  useEffect(() => {
    if (!loading && user) loadSessions();
  }, [loading, user?.user_id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (activeTab === "security") {
      loadSessions();
    } else if (activeTab === "enterprise") {
      EnterpriseApi.getScimStatus().then(setScimStatus).catch(() => {});
    }
  }, [activeTab]);

  const createKey = async () => {
    if (!newKeyName.trim()) return;
    setCreatingKey(true);
    try {
      const r = await fetchWithAuth("/api/v1/api-keys/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: newKeyName.trim() }),
      });
      const data = await r.json();
      if (r.ok && data.key) {
        setNewKeyValue(data.key);
        setApiKeys((prev) => [data, ...prev]);
        setNewKeyName("");
      }
    } catch (e) {
      console.error("Failed to create key", e);
    } finally {
      setCreatingKey(false);
    }
  };

  const revokeKey = async (id: string) => {
    try {
      await fetchWithAuth(`/api/v1/api-keys/${id}`, { method: "DELETE" });
      setApiKeys((prev) => prev.filter((k) => k.id !== id));
    } catch (e) {
      console.error("Failed to revoke key", e);
    }
  };

  const copyKey = (val: string) => {
    navigator.clipboard.writeText(val);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const [gumroadKey, setGumroadKey] = useState("");
  const [activatingLicense, setActivatingLicense] = useState(false);
  const [licenseMessage, setLicenseMessage] = useState<{type: "error"|"success", text: string} | null>(null);

  const activateLicense = async () => {
    if (!gumroadKey.trim()) return;
    setActivatingLicense(true);
    setLicenseMessage(null);
    try {
      let r = await fetchWithAuth("/api/v1/billing/verify-license", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ license_key: gumroadKey.trim() }),
      });
      if (r.status === 404) {
        r = await fetchWithAuth("/billing/verify-license", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ license_key: gumroadKey.trim() }),
        });
      }
      const data = await r.json();
      if (r.ok) {
        const activatedPlan = data.plan || "PRO";
        // Wave 6: profile state is hydrated from /auth/me (cookie-only session);
        // refreshSession below re-reads the updated plan from the server.
        await refreshSession(true);
        setLicenseMessage({ type: "success", text: `${activatedPlan} unlocked successfully! Refreshing...` });
        setTimeout(() => window.location.reload(), 1500);
      } else {
        setLicenseMessage({ type: "error", text: data.detail || "Invalid license key." });
      }
    } catch {
      setLicenseMessage({ type: "error", text: "Failed to contact server." });
    } finally {
      setActivatingLicense(false);
    }
  };

  const TABS = [
    { id: "account",  label: "Account",  icon: User      },
    { id: "team",     label: "Workspace",icon: Users     },
    { id: "billing",  label: "Billing",  icon: CreditCard },
    { id: "api-keys", label: "API Keys", icon: Key       },
    { id: "webhooks", label: "Webhooks", icon: Zap       },
    { id: "security", label: "Security & Sessions", icon: Shield },
    { id: "enterprise", label: "Enterprise & SCIM", icon: Building2 },
  ] as const;

  const layers = useStudioLayers("settings");
  const visibility = panelVisibility(layers.mode, SETTINGS_PANELS, layers.pinned, `settings.panel.${activeTab}`);
  const isShown = (tab: (typeof TABS)[number]["id"]) => visibility.shown.includes(`settings.panel.${tab}`);
  const showPanel = (panelId: string) => {
    const id = panelId.replace("settings.panel.", "") as (typeof TABS)[number]["id"];
    setActiveTab(id);
    if (typeof window !== "undefined") window.history.replaceState(null, "", `#${id}`);
  };

  const cockpitNumbers: CockpitNumber[] = [];
  if (!loading && user) {
    cockpitNumbers.push({ id: "settings.number.plan", label: "Plan", value: plan, tone: "ok" });
    if (keysLoaded) cockpitNumbers.push({ id: "settings.number.api_keys", label: "API keys", value: String(apiKeys.length), tone: "plain" });
    if (sessionsLoaded) cockpitNumbers.push({ id: "settings.number.sessions", label: "Active sessions", value: String(sessions.length), tone: "plain" });
  }

  const numberRows: { label: string; value: string }[] = [];
  if (!loading && user) {
    if (user.name) numberRows.push({ label: "Name", value: user.name });
    if (user.email) numberRows.push({ label: "Email", value: user.email });
    numberRows.push({ label: "Plan", value: badge.label });
    if (user.team_id) numberRows.push({ label: "Team", value: user.team_id });
    if (user.team_role) numberRows.push({ label: "Team role", value: user.team_role });
  }

  return (
    <StudioShell
      pageId="settings"
      title="Settings"
      subtitle="Account, workspace, billing, API keys, webhooks, security and enterprise directory"
      methodLabel={loading ? undefined : badge.label}
      numbers={cockpitNumbers}
      leftCards={
        <>
          <VerdictRail status={loading ? "RUNNING" : user ? "VERIFIED" : "NOT_RUN"} statusLabel={loading ? "Loading" : user ? "Signed in" : "Signed out"} heroes={[]} badge="run" />
          <StudioCard title="Session" testId="settings-session-card">
            <button
              type="button"
              onClick={logout}
              className="w-full rounded border border-hairline bg-carbon px-3 py-2 text-xs font-semibold text-gray-200 hover:border-signal hover:text-signal"
            >
              Sign Out
            </button>
          </StudioCard>
        </>
      }
      numbersColumn={numberRows.length > 0 ? { rows: numberRows } : undefined}
      footer={{ build: null, inputHash: null, runAt: null, acceptance: null }}
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      inventory={SETTINGS_INVENTORY}
    >
      <div className="rounded border border-hairline bg-panel">
        <div className="p-4">
          <div className="flex-1 space-y-5">
            {/* Account tab */}
            {isShown("account") && (
              <SectionCard title="Profile" icon={User}>
                {loading ? (
                  <ProfileSkeleton />
                ) : (
                  <div className="space-y-4">
                    <div>
                      <p className="text-xs text-zinc-400 mb-0.5">Name</p>
                      <p className="text-sm text-white font-medium">{user?.name || "—"}</p>
                    </div>
                    <div>
                      <p className="text-xs text-zinc-400 mb-0.5">Email</p>
                      <p className="text-sm text-white font-medium">{user?.email || "—"}</p>
                    </div>
                    <div>
                      <p className="text-xs text-zinc-400 mb-0.5">Current Plan</p>
                      <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-bold ${badge.color}`}>
                        {badge.label}
                      </span>
                    </div>
                  </div>
                )}
              </SectionCard>
            )}

            {/* Team tab */}
            {isShown("team") && <TeamSettings />}

            {/* Billing tab */}
            {isShown("billing") && (
              <>
                <SectionCard title="Current Plan" icon={CreditCard}>
                  <div className="flex items-center justify-between mb-5">
                    <div>
                      {loading ? (
                        <div className="h-4 w-32 rounded-full bg-[#1e1e1e] mb-2 animate-pulse" data-testid="settings-plan-skeleton" aria-busy="true" />
                      ) : (
                        <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-bold ${badge.color} mb-2`}>
                          {badge.label}
                        </span>
                      )}
                      {loading ? (
                        <div className="h-3 w-72 rounded bg-[#1e1e1e] animate-pulse" />
                      ) : (
                      <p className="text-sm text-gray-400">
                        {plan === "FREE"
                          ? "You are on the Free Sandbox (includes 3D Kinematics & Quarter-Car). Pro & Team require a license key."
                          : plan === "TRIAL"
                          ? user?.trial_status === "EXPIRED"
                            ? "Your evaluation has expired. Activate a Pro or Team license key to restore full access."
                            : "Evaluation mode active. Activate a Pro or Team license key to continue uninterrupted."
                          : plan === "PRO"
                          ? "You have full access to Pro Engineer ($79/mo)."
                          : "Team Pass ($499 per seat/yr) — full access + team features."}
                      </p>
                      )}
                    </div>
                    {plan !== "ENTERPRISE" && (
                      <Link href="/pricing"
                        className="px-4 py-2 bg-signal text-carbon border border-signal text-xs font-bold rounded-xl
                          hover:bg-[#d6f56e] transition-colors shrink-0">
                        Upgrade
                      </Link>
                    )}
                  </div>
                  {plan !== "ENTERPRISE" && (
                    <div className="mt-4 pt-4 border-t border-line-soft">
                      <p className="text-sm font-semibold text-white mb-2">Activate License Key</p>
                      <p className="text-xs text-zinc-400 mb-4">
                        Purchased a license on Gumroad or received a direct team key (SLPRO-...)? Enter your license key here to unlock features instantly.
                      </p>
                      <div className="mb-3">
                        <a
                          href={gumroadProUrl}
                          target={gumroadProIsCheckout ? "_blank" : undefined}
                          rel={gumroadProIsCheckout ? "noopener noreferrer" : undefined}
                          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-signal/10 border border-signal/30 text-xs font-bold text-signal hover:bg-signal/20 transition-all"
                        >
                          Don’t have a license key yet? Get Pro on Gumroad →
                          <ExternalLink size={12} />
                        </a>
                      </div>
                      <div className="flex gap-2">
                        <input
                          type="text"
                          value={gumroadKey}
                          onChange={(e) => setGumroadKey(e.target.value)}
                          placeholder="e.g. XXXXXXXX-XXXXXXXX-XXXXXXXX-XXXXXXXX or SLPRO-PRO-..."
                          className="flex-1 bg-surface-sunken border border-line rounded-xl px-3 py-2 text-sm text-white placeholder:text-zinc-300 focus:outline-none focus:border-signal/60 transition-all font-mono"
                        />
                        <button
                          onClick={activateLicense}
                          disabled={activatingLicense || !gumroadKey.trim()}
                          className="px-4 py-2 bg-signal text-carbon border border-signal text-xs font-bold rounded-xl hover:bg-[#d6f56e] transition-colors disabled:opacity-40 flex items-center gap-1.5"
                        >
                          {activatingLicense ? <Loader2 size={12} className="animate-spin" /> : <Key size={12} />}
                          Verify Key
                        </button>
                      </div>
                      {licenseMessage && (
                        <p className={`mt-2 text-xs ${licenseMessage.type === "error" ? "text-red-400" : "text-signal"}`}>
                          {licenseMessage.text}
                        </p>
                      )}
                    </div>
                  )}
                </SectionCard>
              </>
            )}

            {/* API Keys tab */}
            {isShown("api-keys") && (
              <SectionCard title="API Keys" icon={Key}>
                {!canKeys ? (
                  <div className="text-center py-6">
                    <Key size={32} className="mx-auto text-zinc-300 mb-3" />
                    <p className="text-sm text-zinc-400 mb-4">API key access requires the Pro or Enterprise plan.</p>
                    <Link href="/pricing"
                      className="px-4 py-2 bg-signal text-carbon border border-signal text-xs font-bold rounded-xl hover:bg-[#d6f56e] transition-colors">
                      Upgrade to Pro
                    </Link>
                  </div>
                ) : (
                  <>
                    {/* The password card says changing the password ends every session. It is silent on
                        keys, which survive that by design - revoking them would break an integration
                        someone set up on purpose - so the reader is told here rather than left to
                        assume either way. */}
                    <p data-testid="api-keys-password-note" className="mb-4 text-xs leading-relaxed text-zinc-400">
                      Changing your password does not revoke these keys. They keep working, so an integration
                      you set up on purpose does not break. Revoke a key here when you want it to stop.
                    </p>
                    {/* New key shown once */}
                    {newKeyValue && (
                      <div className="mb-4 p-4 bg-signal/30 border border-signal/40 rounded-xl">
                        <div className="flex items-center gap-1.5 mb-2">
                          <CheckCircle2 size={13} className="text-signal" />
                          <p className="text-xs font-semibold text-signal">Key created — copy it now. It won&apos;t be shown again.</p>
                        </div>
                        <div className="flex items-center gap-2 bg-black/50 rounded-lg px-3 py-2 font-mono text-xs text-gray-300 border border-white/5">
                          <span className="flex-1 truncate">{newKeyValue}</span>
                          <button onClick={() => copyKey(newKeyValue)}
                            className="text-zinc-300 hover:text-white transition-colors shrink-0">
                            {copied ? <CheckCircle2 size={13} className="text-signal" /> : <Copy size={13} />}
                          </button>
                        </div>
                        <button onClick={() => setNewKeyValue(null)}
                          className="mt-2 text-xs text-zinc-300 hover:text-gray-400">
                          I&apos;ve copied the key
                        </button>
                      </div>
                    )}

                    {/* Create form */}
                    <div className="flex gap-2 mb-5">
                      <input type="text" value={newKeyName} onChange={(e) => setNewKeyName(e.target.value)}
                        placeholder="Key name (e.g. Python Script, CI Pipeline)"
                        className="flex-1 bg-surface-sunken border border-line rounded-xl px-3 py-2 text-sm text-white
                          placeholder:text-zinc-300 focus:outline-none focus:border-signal/60 transition-all" />
                      <button onClick={createKey} disabled={creatingKey || !newKeyName.trim()}
                        className="px-4 py-2 bg-signal text-carbon border border-signal text-xs font-bold rounded-xl
                          hover:bg-[#d6f56e] transition-colors disabled:opacity-40 flex items-center gap-1.5">
                        {creatingKey ? <Loader2 size={12} className="animate-spin" /> : <Plus size={12} />}
                        Create
                      </button>
                    </div>

                    {/* Key list */}
                    {loadingKeys ? (
                      <div className="flex items-center justify-center py-6">
                        <Loader2 size={20} className="animate-spin text-zinc-300" />
                      </div>
                    ) : apiKeys.length === 0 ? (
                      <p className="text-sm text-zinc-300 text-center py-4">No API keys yet.</p>
                    ) : (
                      <div className="space-y-2">
                        {apiKeys.map((k) => (
                          <div key={k.id} className="flex items-center justify-between gap-3 px-3 py-2.5
                            bg-surface-sunken border border-line-soft rounded-xl">
                            <div className="min-w-0">
                              <p className="text-xs font-semibold text-white">{k.name}</p>
                              <p className="text-xs text-zinc-300 font-mono mt-0.5">{k.key_prefix}••••••••</p>
                            </div>
                            <div className="flex items-center gap-3 shrink-0">
                              <p className="text-xs text-zinc-300">
                                {k.last_used
                                  ? `Used ${new Date(k.last_used).toLocaleDateString("en-GB")}`
                                  : "Never used"}
                              </p>
                              <button onClick={() => revokeKey(k.id)}
                                className="text-zinc-300 hover:text-red-400 transition-colors">
                                <Trash2 size={13} />
                              </button>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}

                    <div className="mt-4 p-3 bg-surface-sunken border border-line-soft rounded-xl">
                      <p className="text-xs text-zinc-300 leading-relaxed">
                        Use keys in your requests with the <code className="text-gray-400">X-API-Key</code> header.
                        {" "}API docs available at{" "}
                        <a href={`${API_BASE}/docs`} target="_blank" className="text-signal hover:underline">
                          {API_BASE}/docs <ExternalLink size={9} className="inline" />
                        </a>
                      </p>
                    </div>
                  </>
                )}
              </SectionCard>
            )}

            {/* Webhooks tab (Tier C2) */}
            {isShown("webhooks") && (
              <SectionCard title="Webhooks" icon={Zap}>
                <WebhooksCard />
              </SectionCard>
            )}

            {/* Security & Sessions tab */}
            {isShown("security") && (
              <SectionCard title="Security & Active Sessions" icon={Shield}>
                <div className="space-y-6">
                  {/* A password that can only be changed by emailing support is a password nobody
                      can rotate: the panel now changes it in place and says what that ended. */}
                  <ChangePasswordCard />

                  <div>
                    <div className="flex items-center justify-between mb-3">
                      <div>
                        <p className="text-xs font-bold text-white uppercase tracking-wider">Active Device Sessions</p>
                        <p className="text-xs text-zinc-400">Cryptographically tracked JWT sessions with remote revocation</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          onClick={loadSessions}
                          disabled={loadingSessions}
                          className="p-1.5 rounded-lg bg-white/5 hover:bg-white/10 text-gray-400 hover:text-white"
                          title="Refresh sessions"
                        >
                          <RefreshCw size={13} className={loadingSessions ? "animate-spin" : ""} />
                        </button>
                        {sessions.length > 1 && (
                          <button
                            onClick={async () => {
                              try {
                                await EnterpriseApi.revokeAllOtherSessions();
                                await loadSessions();
                              } catch (err) {
                                console.error(err);
                              }
                            }}
                            className="px-2.5 py-1 rounded-lg bg-red-950/40 border border-red-500/30 text-red-400 hover:bg-red-950/60 text-xs font-mono font-semibold"
                          >
                            Revoke All Other Sessions
                          </button>
                        )}
                      </div>
                    </div>

                    {loadingSessions ? (
                      <div className="py-6 flex items-center justify-center">
                        <Loader2 size={20} className="animate-spin text-signal" />
                      </div>
                    ) : sessions.length === 0 ? (
                      <div className="p-4 rounded-xl bg-surface-sunken border border-line-soft text-xs text-gray-400 flex items-center justify-between">
                        <div className="flex items-center gap-2.5">
                          <Laptop size={16} className="text-signal" />
                          <div>
                            <div className="font-semibold text-white">Current Browser Session</div>
                            <div className="text-xs text-zinc-400 font-mono">Authenticated via HTTP-only session cookie</div>
                          </div>
                        </div>
                        <span className="px-2 py-0.5 rounded bg-signal/50 border border-signal/30 text-signal text-xs font-mono">
                          ACTIVE
                        </span>
                      </div>
                    ) : (
                      <div className="space-y-2">
                        {sessions.map((sess) => {
                          const isMobile = sess.device_type?.toLowerCase().includes("mobile") || sess.user_agent?.toLowerCase().includes("mobile");
                          const DevIcon = isMobile ? Smartphone : Laptop;
                          return (
                            <div
                              key={sess.jti}
                              className="flex items-center justify-between p-3 rounded-xl bg-surface-sunken border border-line-soft hover:border-white/10 transition-colors text-xs"
                            >
                              <div className="flex items-center gap-3 min-w-0">
                                <DevIcon size={18} className="text-signal shrink-0" />
                                <div className="min-w-0">
                                  <div className="font-semibold text-white flex items-center gap-2">
                                    <span className="truncate">{sess.user_agent || "Web Browser"}</span>
                                    {sess.is_current && (
                                      <span className="px-1.5 py-0.2 rounded bg-signal border border-signal/30 text-signal text-xs font-mono">
                                        THIS DEVICE
                                      </span>
                                    )}
                                  </div>
                                  <div className="text-xs text-zinc-400 font-mono flex items-center gap-3 mt-0.5">
                                    <span>IP: {sess.ip_address || "127.0.0.1"}</span>
                                    <span>Expires: {new Date(sess.expires_at).toLocaleDateString()}</span>
                                  </div>
                                </div>
                              </div>

                              <button
                                onClick={async () => {
                                  setRevokingJti(sess.jti);
                                  try {
                                    await EnterpriseApi.revokeSession(sess.jti);
                                    setSessions((prev) => prev.filter((s) => s.jti !== sess.jti));
                                  } catch (err) {
                                    console.error("Revoke session error", err);
                                  } finally {
                                    setRevokingJti(null);
                                  }
                                }}
                                disabled={revokingJti === sess.jti}
                                className="px-2.5 py-1 rounded bg-white/5 hover:bg-red-950/40 hover:text-red-400 border border-white/10 hover:border-red-500/30 text-gray-400 text-xs transition-colors shrink-0 flex items-center gap-1"
                              >
                                {revokingJti === sess.jti ? <Loader2 size={11} className="animate-spin" /> : <Trash2 size={11} />}
                                Revoke
                              </button>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>

                  <div className="pt-4 border-t border-line-soft">
                    <button
                      onClick={signOutEverywhere}
                      className="px-3 py-1.5 rounded-lg border border-red-500/30 text-red-500 hover:bg-red-950/20 text-xs transition-colors"
                    >
                      Sign out of all sessions
                    </button>
                  </div>
                </div>
              </SectionCard>
            )}

            {/* Enterprise & SCIM Tab */}
            {isShown("enterprise") && (
              <SectionCard title="Enterprise Directory & SCIM Provisioning" icon={Building2}>
                <div className="space-y-6">
                  {!isEnterprise ? (
                    <div className="text-center py-6">
                      <Building2 size={32} className="mx-auto text-zinc-300 mb-3" />
                      <p className="text-sm text-gray-400 mb-2 font-semibold">Enterprise Directory Integration</p>
                      <p className="text-xs text-zinc-400 mb-4 max-w-md mx-auto">
                        Automated user lifecycle management via SCIM 2.0 and SAML/SSO authentication requires the Enterprise plan.
                      </p>
                      <a
                        href="mailto:omarmomen685@gmail.com?subject=Enterprise%20Inquiry"
                        className="px-4 py-2 bg-signal text-carbon text-xs font-bold rounded-xl hover:brightness-110 inline-block"
                      >
                        Contact Sales
                      </a>
                    </div>
                  ) : (
                    <>
                      {/* SCIM Provisioning Card */}
                      <div className="p-4 rounded-xl bg-surface-sunken border border-line-soft space-y-3">
                        <div className="flex items-center justify-between">
                          <div className="flex items-center gap-2 text-white font-bold text-sm">
                            <CheckCircle2 size={16} className="text-signal" />
                            SCIM 2.0 User Provisioning
                          </div>
                        </div>
                        <p className="text-xs text-gray-400">
                          Configure your IdP (Okta, Microsoft Entra ID, PingFederate) to automatically provision and de-provision engineering team members.
                        </p>
                        <div className="p-2.5 rounded-lg bg-black/60 border border-white/5 font-mono text-xs text-gray-300">
                          <span className="text-zinc-400">SCIM Endpoint:</span>{" "}
                          <code className="text-signal">{appOrigin}/api/v1/scim/v2</code>
                        </div>
                      </div>

                      {/* SAML / SSO Card */}
                      <div className="p-4 rounded-xl bg-surface-sunken border border-line-soft space-y-3">
                        <div className="flex items-center justify-between">
                          <div className="flex items-center gap-2 text-white font-bold text-sm">
                            <Shield size={16} className="text-signal" />
                            SAML 2.0 Single Sign-On (SSO)
                          </div>
                          <span className="px-2 py-0.5 rounded bg-signal/50 border border-signal/30 text-signal text-xs font-mono font-bold">
                            READY
                          </span>
                        </div>
                        <p className="text-xs text-gray-400">
                          Enforce mandatory SSO authentication for all engineers in your organization.
                        </p>
                        <div className="space-y-1.5 font-mono text-xs">
                          <div className="p-2 rounded bg-black/40 border border-white/5 text-gray-400">
                            <span className="text-zinc-400">ACS URL:</span>{" "}
                            <code className="text-white">{appOrigin}/api/v1/saml/acs</code>
                          </div>
                          <div className="p-2 rounded bg-black/40 border border-white/5 text-gray-400">
                            <span className="text-zinc-400">Entity ID:</span>{" "}
                            <code className="text-white">{appOrigin}/saml/metadata</code>
                          </div>
                        </div>
                      </div>

                      <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.06] text-xs text-gray-400 flex items-center justify-between">
                        <span>Tamper-evident cryptographic audit logs are active for all directory events.</span>
                        <Link href="/audit" className="text-signal hover:underline flex items-center gap-1 font-mono">
                          View Audit Logs <ExternalLink size={11} />
                        </Link>
                      </div>
                    </>
                  )}
                </div>
              </SectionCard>
            )}
          </div>
        </div>
        <PanelChips
          panels={SETTINGS_PANELS}
          activeId={`settings.panel.${activeTab}`}
          pinned={layers.pinned}
          onShow={showPanel}
          onPin={layers.pin}
          variant="in-card"
        />
      </div>
    </StudioShell>
  );
}
