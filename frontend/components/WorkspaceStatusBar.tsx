"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useWorkspace, DEFAULT_VEHICLE_ID, DEFAULT_SETUP_ID, DEFAULT_TRACK_ID } from "../contexts/WorkspaceContext";
import { useAuth } from "../contexts/AuthContext";
import { describeTrackLike } from "../lib/runLabels";
import TruncatedLabel from "./TruncatedLabel";
import {
  Wrench,
  Car,
  Layers,
  ShieldCheck,
  Flag,
  RotateCcw,
  ChevronDown,
  SlidersHorizontal,
  ExternalLink,
  Sparkles,
} from "lucide-react";

/**
 * The fade at a cut edge of the phone row. The bar's own colour is opaque for the last 40% of the
 * band, so a value that runs off the edge dissolves into the bar rather than being sliced mid-word;
 * the remaining 60% is the soft ramp back to the content.
 */
const STRIP_EDGE_FADE_RIGHT =
  "linear-gradient(to left, #09090c 0%, #09090c 40%, rgba(9,9,12,0.72) 68%, rgba(9,9,12,0) 100%)";
const STRIP_EDGE_FADE_LEFT =
  "linear-gradient(to right, #09090c 0%, #09090c 40%, rgba(9,9,12,0.72) 68%, rgba(9,9,12,0) 100%)";

export default function WorkspaceStatusBar() {
  // Which sides of the phone row have content off-screen. A 2 px slack keeps sub-pixel layout from
  // lighting an edge that has nothing behind it.
  const stripRowRef = useRef<HTMLDivElement | null>(null);
  const [stripEdges, setStripEdges] = useState({ left: false, right: false });
  const updateStripEdges = useCallback(() => {
    const el = stripRowRef.current;
    if (!el) return;
    const left = el.scrollLeft > 2;
    const right = el.scrollLeft + el.clientWidth < el.scrollWidth - 2;
    setStripEdges((prev) => (prev.left === left && prev.right === right ? prev : { left, right }));
  }, []);
  useEffect(() => {
    updateStripEdges();
    window.addEventListener("resize", updateStripEdges);
    return () => window.removeEventListener("resize", updateStripEdges);
  }, [updateStripEdges]);

  const {
    mode,
    setMode,
    vehicle: vehicleRaw,
    pageVehicle,
    setup: setupRaw,
    track: trackRaw,
    tire,
    simulation,
    validation,
    telemetry,
    sessionName,
    modelVersion,
    confirmedRunId,
    runCheck,
    resetToDefaults,
  } = useWorkspace();

  // No invented defaults: until a real profile is loaded, say so. The numbers in the
  // detail cards are the studios' starting values, labelled as such.
  const vehicle =
    vehicleRaw.id === DEFAULT_VEHICLE_ID
      ? { ...vehicleRaw, version: "default" }
      : vehicleRaw;
  // A page that runs a car other than the workspace selection says so here, so
  // the header never names a car the page is not solving with.
  const shownVehicle = pageVehicle ?? vehicle;
  const setup =
    setupRaw.id === DEFAULT_SETUP_ID
      ? { ...setupRaw, version: "default" }
      : setupRaw;
  const track = trackRaw;
  const trackIsDefault = trackRaw.id === DEFAULT_TRACK_ID;

  const { user } = useAuth();
  const [isExpanded, setIsExpanded] = useState(false);

  const getValidationBadge = (status: string) => {
    switch (status) {
      case "VALIDATED":
        return "bg-black/30 border-signal/40 text-signal";
      case "CONDITIONAL":
        return "bg-black/30 border-signal/40 text-signal";
      case "EXPERIMENTAL":
        return "bg-black/30 border-signal/40 text-signal";
      case "SIMULATION ONLY (UNCORRELATED)":
      case "SIMULATION ONLY":
        return "bg-black/30 border-white/20 text-gray-300";
      case "OUT-OF-DOMAIN":
      default:
        return "bg-rose-950/60 border-rose-500/40 text-rose-400";
    }
  };

  return (
    <div id="workspace-status-bar" className="relative w-full bg-[#09090c] border-b border-white/[0.08] select-none z-30 shrink-0">
      {/* A phone shows one row that scrolls sideways. Where it is cut, the row fades out instead of
          ending mid-word, and the fade appears only on the side that still has content behind it, so
          nothing is ever hidden once the row has been scrolled to its end. */}
      <div
        aria-hidden
        data-strip-edge="left"
        style={{ opacity: stripEdges.left ? 1 : 0, backgroundImage: STRIP_EDGE_FADE_LEFT }}
        className="pointer-events-none absolute inset-y-0 left-0 z-10 w-14 transition-opacity duration-150 sm:hidden"
      />
      <div
        aria-hidden
        data-strip-edge="right"
        style={{ opacity: stripEdges.right ? 1 : 0, backgroundImage: STRIP_EDGE_FADE_RIGHT }}
        className="pointer-events-none absolute inset-y-0 right-0 z-10 w-14 transition-opacity duration-150 sm:hidden"
      />
      {/* ── Sleek Collapsed Ribbon (Default State - Zero Horizontal Scrollbar) ── */}
      {/* On a phone the bar is one scrollable row: every value stays whole, the bar stays one row
          tall, and the page itself never scrolls sideways. From sm up there is room, so it wraps. */}
      <div
        ref={stripRowRef}
        onScroll={updateStripEdges}
        style={{ scrollbarWidth: "none" }}
        className="min-h-[34px] px-4 sm:px-6 py-1 flex flex-nowrap items-center justify-between gap-x-3 gap-y-1 overflow-x-auto whitespace-nowrap text-xs font-mono [&::-webkit-scrollbar]:hidden sm:flex-wrap sm:overflow-visible sm:whitespace-normal"
      >
        
        {/* Left: Essential Context Summary */}
        {/* The context takes the room it has from sm up, so the status cluster stays on the first
            line instead of being pushed onto one of its own. */}
        <div className="flex flex-nowrap items-center gap-x-2.5 gap-y-1 sm:min-w-0 sm:flex-1 sm:flex-wrap [&>*]:shrink-0">
          {/* Read-Only Workspace Environment Indicator */}
          <div
            className="px-2 py-0.5 rounded border border-white/10 bg-white/[0.03] text-gray-300 font-bold text-xs tracking-wider flex items-center gap-1.5 shrink-0 cursor-default"
            title="Workspace Environment (Read-only)"
          >
            <span className="w-1.5 h-1.5 rounded-full bg-signal" />
            <span>{process.env.NODE_ENV === "production" ? "PRODUCTION" : "LOCAL / DEV"}</span>
          </div>

          <span className="text-white/20 shrink-0">|</span>

          {/* Active Vehicle */}
          <div className="flex items-center gap-1.5 text-gray-300 min-w-0" title={pageVehicle ? `${pageVehicle.name} (${pageVehicle.version}): ${pageVehicle.note}` : `Active Vehicle: ${vehicle.name}${vehicle.version === "default" ? " (default, no profile loaded)" : ` (${vehicle.version})`}`}>
            <Car size={12} className="text-signal shrink-0" />
            <span className="text-zinc-400 text-xs uppercase font-bold tracking-wider shrink-0">Vehicle:</span>
            {/* TruncatedLabel does the truncation, with its tooltip and its aria-label carrying the
                whole value. It is given no width or CSS truncation of its own: the chip clipped a
                second time on top of the middle ellipsis, which is what read as broken ("GT3
                class-typi…not measur…", two cuts inside one chip). The row scrolls on a phone and
                wraps above it, so the label never needs the container to cut it. */}
            <TruncatedLabel
              label="Active Vehicle"
              value={shownVehicle.name}
              max={20}
              maxWide={64}
              className="font-semibold text-white"
            />
            <span className="px-1.5 py-0.2 rounded bg-white/5 border border-white/10 text-xs text-signal font-bold shrink-0">
              {shownVehicle.version}
            </span>
          </div>

          <span className="text-white/20 hidden md:inline shrink-0">|</span>

          {/* Active Setup (md+) */}
          <div className="flex items-center gap-1.5 text-gray-300 min-w-0" title={`Active Setup: ${setup.name}${setup.version === "default" ? " (default, no setup loaded)" : ` (${setup.version})`}`}>
            <Wrench size={12} className="text-signal shrink-0" />
            <span className="text-zinc-400 text-xs uppercase font-bold tracking-wider shrink-0">Setup:</span>
            <TruncatedLabel
              label="Active Setup"
              value={setup.name}
              max={18}
              maxWide={64}
              className="font-medium text-gray-200"
            />
            <span className="px-1.5 py-0.2 rounded bg-black/30 border border-signal/30 text-xs text-signal font-bold shrink-0">
              {setup.version}
            </span>
          </div>

          <span className="text-white/20 hidden md:inline shrink-0">|</span>

          {/* Active track or road profile (xl+) - SL-11: same classifier as the report */}
          <div
            className="flex items-center gap-1.5 text-gray-300 min-w-0"
            title={`Active ${describeTrackLike(track.name).kind}: ${track.name}`}
          >
            <Flag size={12} className="text-signal shrink-0" />
            <span className="text-zinc-400 text-xs uppercase font-bold tracking-wider shrink-0">
              {describeTrackLike(track.name).kind}:
            </span>
            <TruncatedLabel
              label={describeTrackLike(track.name).kind}
              value={track.name}
              max={16}
              maxWide={64}
              className="font-medium text-gray-200"
            />
            {trackIsDefault ? (
              <span className="px-1.5 py-0.2 rounded bg-black/30 border border-signal/30 text-xs text-signal font-bold shrink-0">default</span>
            ) : null}
          </div>
        </div>

        {/* Right: Trial Indicator, Validation Badge & Expandable Drawer Toggle */}
        <div className="flex items-center gap-2 shrink-0">
          {/* Trial badge: only for genuinely active trials - never for PRO/ENTERPRISE
              and never once trial_expires_at has passed (no "Day 8 of 7") */}
          {(user?.is_trial || user?.plan === "TRIAL") &&
            user?.plan !== "PRO" && user?.plan !== "ENTERPRISE" &&
            (!user?.trial_expires_at || new Date(user.trial_expires_at).getTime() > Date.now()) && (
            <Link
              href="/evaluation"
              className="px-2 py-0.5 rounded border border-signal/40 bg-signal/10 text-signal hover:bg-signal/20 text-xs font-bold tracking-wider flex items-center gap-1.5 shrink-0 transition-all"
              title="Active 7-Day Engineering Trial — Click to view Trial Hub"
            >
              <Sparkles size={11} className="text-signal" />
              <span className="hidden sm:inline">7-DAY TRIAL</span>
              <span className="text-xs px-1 py-0.2 rounded bg-signal/20 font-mono">HUB</span>
            </Link>
          )}

          <div
            className={`px-2 py-0.5 rounded border text-xs font-bold flex items-center gap-1.5 ${getValidationBadge(
              validation.status
            )}`}
            title={`Validation Status: ${validation.status}${validation.status === "VALIDATED" && validation.score >= 85 ? ` (${Math.round(validation.score)}% confidence score)` : " (No Active Telemetry Fit)"}`}
          >
            <ShieldCheck size={11} />
            <span>{validation.status}</span>
            {validation.status === "VALIDATED" && validation.score >= 85 ? (
              <span className="font-mono">({Math.round(validation.score)}%)</span>
            ) : null}
          </div>

          {/* Expand / Collapse Button */}
          <button
            id="status-bar-expand-toggle"
            type="button"
            onClick={() => setIsExpanded(!isExpanded)}
            aria-expanded={isExpanded}
            aria-label="Toggle Workspace Context Panel"
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold border transition-all ${
              isExpanded
                ? "bg-signal/15 border-signal/40 text-signal shadow-[0_0_12px_rgba(200,240,75,0.12)]"
                : "bg-white/[0.04] border-white/[0.08] text-gray-300 hover:text-white hover:bg-white/[0.08]"
            }`}
          >
            <SlidersHorizontal size={11} className={isExpanded ? "text-signal" : "text-gray-400"} />
            <span className="hidden sm:inline">{isExpanded ? "Collapse" : "Workspace Details"}</span>
            <ChevronDown size={11} className={`transition-transform duration-200 ${isExpanded ? "rotate-180 text-signal" : "text-gray-400"}`} />
          </button>
        </div>

      </div>

      {/* ── Expandable Engineering Context Drawer ── */}
      {isExpanded && (
        <div id="workspace-status-drawer" className="w-full bg-[#0e0e13] border-t border-white/[0.06] shadow-2xl px-4 sm:px-6 py-4 animate-in slide-in-from-top-1 duration-150">
          <div className="max-w-[1560px] mx-auto flex flex-col gap-3.5">
            
            {/* Header / Subtitle */}
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-signal">
                <Layers size={14} />
                <span>Active Engineering Workspace State & Parameters</span>
              </div>
              <span className="text-xs text-zinc-400 font-mono">
                Session: <strong className="text-gray-300">{sessionName}</strong>
              </span>
            </div>

            {/* 4-Card Responsive Engineering Matrix */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs font-mono">
              
              {/* Card 1: Active Vehicle */}
              <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/[0.06] hover:border-white/[0.12] transition-colors flex flex-col justify-between">
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-gray-400 font-bold uppercase flex items-center gap-1.5 text-xs tracking-wider">
                      <Car size={13} className="text-signal" /> Active Vehicle
                    </span>
                    <span className="px-1.5 py-0.2 rounded bg-white/5 border border-white/10 text-xs text-signal font-bold">
                      {vehicle.version}
                    </span>
                  </div>
                  <div className="font-semibold text-white text-sm truncate">{vehicle.name}</div>
                  <div className="text-xs text-gray-400 space-y-0.5 pt-1">
                    <div><span className="text-zinc-400">Total Mass:</span> {vehicle.mass_kg} kg</div>
                    <div><span className="text-zinc-400">Wheelbase:</span> {vehicle.wheelbase_m} m</div>
                  </div>
                </div>
                <Link
                  href="/garage"
                  className="mt-3 text-xs text-signal hover:underline font-semibold flex items-center gap-1"
                >
                  Configure in Garage <ExternalLink size={10} />
                </Link>
              </div>

              {/* Card 2: Active Setup */}
              <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/[0.06] hover:border-white/[0.12] transition-colors flex flex-col justify-between">
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-gray-400 font-bold uppercase flex items-center gap-1.5 text-xs tracking-wider">
                      <Wrench size={13} className="text-signal" /> Active Setup
                    </span>
                    <span className="px-1.5 py-0.2 rounded bg-black/30 border border-signal/30 text-xs text-signal font-bold">
                      {setup.version}
                    </span>
                  </div>
                  <div className="font-semibold text-white text-sm truncate">{setup.name}</div>
                  <div className="text-xs text-gray-400 space-y-0.5 pt-1">
                    <div><span className="text-zinc-400">Spring Front:</span> {setup.k_spring_front.toLocaleString()} N/m</div>
                    <div><span className="text-zinc-400">Spring Rear:</span> {setup.k_spring_rear.toLocaleString()} N/m</div>
                    <div><span className="text-zinc-400">Damper Front:</span> {setup.c_damper_front.toLocaleString()} Ns/m</div>
                  </div>
                </div>
                <Link
                  href="/quarter-car"
                  className="mt-3 text-xs text-signal hover:underline font-semibold flex items-center gap-1"
                >
                  Tune in Simulation <ExternalLink size={10} />
                </Link>
              </div>

              {/* Card 3: Track & Conditions */}
              <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/[0.06] hover:border-white/[0.12] transition-colors flex flex-col justify-between">
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-gray-400 font-bold uppercase flex items-center gap-1.5 text-xs tracking-wider">
                      <Flag size={13} className="text-signal" /> Circuit & Tires
                    </span>
                    <span className="text-xs text-signal font-bold font-mono">{track.length_m.toLocaleString()} m</span>
                  </div>
                  <div className="font-semibold text-white text-sm truncate">{track.name}</div>
                  <div className="text-xs text-gray-400 space-y-0.5 pt-1">
                    <div><span className="text-zinc-400">Track Temp:</span> {track.track_temp_c}°C ({track.weather})</div>
                    <div><span className="text-zinc-400">Tire Model:</span> {tire.name}</div>
                    <div><span className="text-zinc-400">Pressure (assumed, not used by the tire model):</span> {tire.nominal_pressure_kpa} kPa</div>
                  </div>
                </div>
                <div className="mt-3 text-xs text-gray-400 truncate">
                  <span className="text-zinc-400">Telemetry:</span> {telemetry.sessionId}
                </div>
              </div>

              {/* Card 4: Solver & Validation */}
              <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/[0.06] hover:border-white/[0.12] transition-colors flex flex-col justify-between">
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-gray-400 font-bold uppercase flex items-center gap-1.5 text-xs tracking-wider">
                      <ShieldCheck size={13} className="text-signal" /> Governance & Solver
                    </span>
                    <span className={`px-1.5 py-0.2 rounded border text-xs font-bold ${getValidationBadge(validation.status)}`}>
                      {Math.round(validation.score)}% Score
                    </span>
                  </div>
                  <div className="font-semibold text-signal text-sm">{validation.status}</div>
                  <div className="text-xs text-gray-400 space-y-0.5 pt-1">
                    <div><span className="text-zinc-400">Solver:</span> {simulation.solverInfo.solver}</div>
                    <div><span className="text-zinc-400">Model Ver:</span> {modelVersion}</div>
                    <div><span className="text-zinc-400">Build:</span> {simulation.solverInfo.build}</div>
                  </div>
                </div>
                <Link
                  href={
                    runCheck === "confirmed" && confirmedRunId
                      ? `/report?run_id=${encodeURIComponent(confirmedRunId)}`
                      : "/report"
                  }
                  className="mt-3 text-xs text-signal hover:underline font-semibold flex items-center gap-1 truncate"
                >
                  {/* The bar used to print the workspace's remembered run id. A remembered id is not
                      a run: the registry has to return it first (see confirmedRunId in the context),
                      and until it answers this line says so rather than printing something that may
                      be false. */}
                  Active Run:{" "}
                  {runCheck === "confirmed" && confirmedRunId
                    ? confirmedRunId
                    : runCheck === "checking"
                    ? "checking…"
                    : runCheck === "unverified"
                    ? "not verified"
                    : "no run yet"}{" "}
                  <ExternalLink size={10} />
                </Link>
              </div>

            </div>

            {/* Action Footer */}
            <div className="flex items-center justify-between pt-2.5 border-t border-white/[0.06] text-xs">
              <button
                type="button"
                onClick={resetToDefaults}
                className="px-3 py-1.5 rounded-lg border border-red-500/20 text-red-400 hover:bg-red-500/10 text-xs font-mono flex items-center gap-1.5 transition-colors"
              >
                <RotateCcw size={12} />
                Reset Workspace to Defaults
              </button>

              <button
                type="button"
                onClick={() => setIsExpanded(false)}
                className="px-3 py-1.5 rounded-lg bg-white/[0.05] hover:bg-white/[0.1] text-gray-300 hover:text-white text-xs font-medium transition-colors flex items-center gap-1.5"
              >
                <ChevronDown size={12} className="rotate-180" />
                Collapse Panel
              </button>
            </div>

          </div>
        </div>
      )}
    </div>
  );
}
