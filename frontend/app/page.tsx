"use client";

import React from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import { useAuth } from "../contexts/AuthContext";
import CommandCenterWorkspace from "../components/CommandCenterWorkspace";
import FlagshipApexSim from "../components/v2/FlagshipApexSim";
import FlagshipTwin from "../components/v2/FlagshipTwin";
import MeasuredValidationPanel from "../components/v2/MeasuredValidationPanel";
import StatusPill from "../components/v2/StatusPill";

// The 3D canvas is a client-side chunk. While it loads, the panel says what it is about to
// show instead of sitting there as an empty bordered box, which reads as a broken page on a
// cold start or a slow connection.
const LandingHero3D = dynamic(() => import("../components/v2/LandingHero3D"), {
  ssr: false,
  loading: () => (
    <div data-testid="landing-hero-loading" className="h-[360px] border border-hairline bg-panel p-4">
      <p className="text-xs font-semibold uppercase tracking-[0.18em] text-gray-400">
        Loading the front-view schematic
      </p>
      <p className="mt-2 text-xs text-gray-400">
        Schematic double-wishbone, front view, default formula-car hardpoints. Animated bump and droop
        of about +/-50 mm. Not a solver output.
      </p>
    </div>
  ),
});

// Claims ledger. Every row names its evidence, and a row that is open says so.
const CLAIMS: { claim: string; status: string; evidence: string }[] = [
  { claim: "Quarter-car modal frequencies match the exact coupled 2-DOF roots (< 0.5%)", status: "VERIFIED", evidence: "Benchmark B-01" },
  { claim: "Damper cycle energy: linear c_eff = c, bilinear (c_c + c_r)/2", status: "VERIFIED", evidence: "Benchmark B-02" },
  { claim: "Standard .tir files (PKY1 = -15) give positive cornering stiffness", status: "VERIFIED", evidence: "Benchmark B-03" },
  { claim: "Full-car heave mode matches the hand calculation on a symmetric car", status: "VERIFIED", evidence: "Benchmark B-04" },
  { claim: "Vehicle statics and lateral load transfer against a measured car", status: "VERIFIED", evidence: "NHTSA 1998 Civic, six rows in the measured-data table above, produced on 5967d1ac and not re-run since" },
  { claim: "Handling diagram reproduces a measured car's understeer behaviour", status: "FAILED", evidence: "Two rows fail on the same car (front weight fraction, understeer slope), and the KIT IONIQ 5 diagram calls an understeering car neutral. Open defect." },
  { claim: "Transient lap correlation against a measured car", status: "NOT_RUN", evidence: "Stanford VW Golf: partial result from the 5 December build, not re-run on the current build because the dataset is not committed and is not on the harness machine." },
  // This row used to read "Tire models are assumed class-typical baselines, not published data
  // (ASSUMED_DEFAULT)", which #700 made false for one of the three: the benchmark wall about
  // eighty lines above names the third as a published coefficient set. One page cannot say both.
  // The three tyres are not the same, so the row names the split instead of softening it: two
  // presets that are assumed, and one published set that is still not a measurement of anything
  // modelled here, whose load and camber ranges are not stated in the copies it came from
  // (docs/validation/published-tyre-235-60r16.md). "Published" must not read as "measured".
  { claim: "Tire model fit against measured tire data", status: "NOT_RUN", evidence: "Sixteen measured TYDEX curves from the KIT inner-drum campaign are vendored in datasets/kit_inner_drum_2025 (66 files, added 10 December), and nothing in the product is fitted to them: scripts/validation/tyre_moments_kit.py compares moments against them without fitting a coefficient. Two of the three reference tires are assumed class-typical baselines (ASSUMED_DEFAULT). The third is a published 235/60 R16 91V Pacejka set (PUBLISHED_REF): published coefficient values for that tire, not a measurement of any tire modelled here, and the load and camber ranges behind them are not known to us." },
  { claim: "Elastokinematic toe compliance", status: "OUT_OF_DOMAIN", evidence: "Not modeled (rigid links and joints)" },
];

//: Split out so the ledger can show the verified rows as one counted line and give the FAILED row
//: the room it deserves. Nothing is dropped: every claim is still on the page with its evidence.
const VERIFIED_CLAIMS = CLAIMS.filter((c) => c.status === "VERIFIED");
const FAILED_CLAIM = CLAIMS.find((c) => c.status === "FAILED") ?? CLAIMS[0];
const OPEN_CLAIMS = CLAIMS.filter((c) => c.status !== "VERIFIED" && c.status !== "FAILED");

export default function HomePage() {
  const { user } = useAuth();

  return (
    <div className="min-h-full w-full bg-carbon text-white selection:bg-signal selection:text-carbon">
      {/* 1. Hero */}
      <section className="border-b border-hairline px-4 pb-16 pt-14 sm:px-6">
        <div className="mx-auto grid max-w-[1280px] grid-cols-1 gap-10 lg:grid-cols-12">
          <div className="space-y-6 lg:col-span-7">
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-signal">SuspensionLab Studio</p>
            <h1 className="font-[var(--font-display)] text-3xl font-bold leading-[1.1] tracking-tight sm:text-4xl lg:text-5xl">
              ApexSim 2.0 runs the lap and shows its own error. Twin is the next flagship.
            </h1>
            <p className="max-w-2xl text-base leading-relaxed text-gray-400">
              ApexSim 2.0 runs the lap today. Twin fits the model to a customer&apos;s own logged lap.
              Every result carries its solver build, run ID and input hash.
            </p>
            <div className="flex flex-wrap items-center gap-3 pt-1">
              <Link href="/apexsim" className="rounded border border-signal bg-signal px-5 py-3 text-sm font-bold text-carbon transition-colors hover:bg-[#d6f56e]">
                Open ApexSim 2.0 Studio -&gt;
              </Link>
              <Link href="/kinematics" className="rounded border border-hairline bg-panel px-5 py-3 text-sm font-semibold text-white transition-colors hover:bg-white/[0.06]">
                Open Kinematics Sandbox -&gt;
              </Link>
              <Link href="/pricing" className="px-2 py-3 text-xs text-gray-400 transition-colors hover:text-signal">
                View Pro &amp; Team Passes ($79/mo)
              </Link>
            </div>
            {user && (
              <a href="#command-center" className="inline-block text-xs text-gray-300 hover:text-signal">
                Jump to Engineering Command Center
              </a>
            )}
          </div>

          {/* One WebGL canvas on desktop, and the same card in 2D below lg, as the visual rules ask.
              The capability list that used to sit under it was a wall of text describing the app; the
              four proof blocks below do that job with evidence instead. */}
          <aside aria-label="The front suspension, drawn" className="lg:col-span-5">
            <div className="hidden lg:block">
              <LandingHero3D />
            </div>
            <div className="lg:hidden rounded border border-hairline bg-panel p-5">
              <p className="text-xs font-semibold uppercase tracking-[0.18em] text-gray-400">Schematic double wishbone</p>
              <p className="mt-2 text-xs text-gray-400">
                Front view, default formula-car hardpoints, animated bump and droop of about +/-50 mm.
                Not a solver output.
              </p>
            </div>
          </aside>
        </div>
      </section>

      {/* 2. The two flagships */}
      <section
        id="flagships"
        data-testid="flagships"
        aria-labelledby="flagships-title"
        className="border-b border-hairline px-4 py-14 sm:px-6"
      >
        <div className="mx-auto max-w-[1280px] space-y-6">
          <div className="max-w-3xl space-y-3">
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-signal">The two flagships</p>
            <h2 id="flagships-title" className="font-[var(--font-display)] text-2xl font-bold text-white sm:text-3xl">
              One engine runs today. The other one is next.
            </h2>
            <p className="text-sm leading-relaxed text-gray-400">
              ApexSim 2.0 is the lap simulator, and it is live now. Twin is the twin that fits our
              model to a customer&apos;s own logged lap; it is specified and drawn, not built, and it
              is not for sale. The two are labelled differently on purpose, because they are at
              different stages and a page that blurs that is worth nothing to an engineer.
            </p>
          </div>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <div className="lg:col-span-7">
              <FlagshipApexSim />
            </div>
            <div className="lg:col-span-5">
              <FlagshipTwin />
            </div>
          </div>
        </div>
      </section>

      {/* 3. Measured data: what passed, what failed, and what could not be tested */}
      <MeasuredValidationPanel />

      {/* 4. Claims ledger. The FAILED row keeps its own words: this is the only place on the page
             where the app admits something is wrong, and shortening the page must not turn it into a
             line of general honesty. The verified rows are one counted line that still names them. */}
      <section aria-labelledby="claims-title" className="border-b border-hairline px-4 py-12 sm:px-6">
        <div className="mx-auto max-w-[1280px] space-y-4">
          <h2 id="claims-title" className="font-[var(--font-display)] text-2xl font-bold">Claims ledger</h2>
          <p className="max-w-3xl text-sm text-gray-400">
            What we claim, what we check it against, and what is still open. A VERIFIED row is checked
            against something independent of the code that produced it.
          </p>

          <p className="text-xs leading-relaxed text-gray-300" data-testid="claims-verified-line">
            <span className="mr-2 rounded border border-signal/40 px-1.5 py-0.5 font-mono text-xs text-signal">5 VERIFIED</span>
            {VERIFIED_CLAIMS.map((c, i) => (
              <span key={c.claim}>
                {i > 0 ? " · " : ""}
                {c.claim} <span className="text-zinc-500">({c.evidence})</span>
              </span>
            ))}
          </p>

          <div className="rounded border border-rose-500/40 bg-rose-950/20 p-4" data-testid="claims-failed-row">
            <div className="flex flex-wrap items-baseline gap-2">
              <StatusPill status="FAILED" />
              <span className="text-sm font-semibold text-white">{FAILED_CLAIM.claim}</span>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-gray-300">{FAILED_CLAIM.evidence}</p>
          </div>

          {/* The open claims keep their full evidence behind a disclosure rather than being deleted:
              at this page's height a collapsed summary costs one line and the reason is one click
              away, which is the trade for anything that will not fit. */}
          <ul className="space-y-1">
            {OPEN_CLAIMS.map((c) => (
              <li key={c.claim}>
                <details className="group">
                  <summary className="flex cursor-pointer flex-wrap items-baseline gap-2 text-xs text-gray-300">
                    <StatusPill status={c.status} />
                    <span className="font-medium text-white">{c.claim}</span>
                    <span className="text-gray-500 group-open:hidden">why</span>
                  </summary>
                  <p className="mt-1 pl-1 text-xs leading-relaxed text-gray-400">{c.evidence}</p>
                </details>
              </li>
            ))}
          </ul>
        </div>
      </section>

      {user && (
        <section id="command-center" aria-label="Engineering Command Center">
          <CommandCenterWorkspace />
        </section>
      )}
    </div>
  );
}
