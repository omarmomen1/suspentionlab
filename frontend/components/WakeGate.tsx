"use client";

/**
 * components/WakeGate.tsx — the waking-up state for a cold start.
 *
 * The studio and the API both sleep when idle on the free plan. A visitor arriving
 * after a quiet spell waits while the API boots behind the studio's /api proxy,
 * and until now the page they sat on said nothing, then failed like a broken app.
 *
 * This gate sits in the root layout. It asks /api/wake whether the service is
 * answering, and while it is not, it covers the page with one calm panel that
 * names the step being waited on, counts the seconds and keeps trying. Nothing
 * about that panel is an error: the studio knows the service has not answered, not
 * that anything failed, and the copy never claims otherwise.
 *
 * Two rules shape the code:
 *
 *  - A warm visit never sees it. The panel is only mounted once the probe has
 *    actually failed to get an answer, so an API that replies in milliseconds
 *    produces no flash and no delay on the page.
 *  - When it resolves, the page is revealed rather than patched. The page's first
 *    loads ran while the service was asleep, so they are re-run once (a remount at
 *    the moment the service answers) instead of leaving stale "could not be
 *    reached" cards behind the panel. The panel is a fixed overlay, so lifting it
 *    moves nothing underneath.
 */

import React, { useEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { useApiWake } from "../hooks/useApiWake";
import {
  WAKE_REVEAL_MS,
  formatWakeClock,
  isWakeGated,
  wakeBody,
  wakeHeadline,
  wakeServiceDetail,
  wakeShowsStatusLink,
  wakeSlowNote,
  wakeStages,
  type WakeStageStatus,
  wakeGateVisible,
} from "../lib/wake";

export interface WakePanelProps {
  /** True once the service has answered: the panel switches to its resolved state. */
  awake: boolean;
  elapsedSeconds: number;
  answeredMs: number | null;
  onCheckAgain: () => void;
}

const MARKER: Record<WakeStageStatus, string> = {
  done: "border-signal bg-signal",
  active: "border-signal bg-transparent",
  waiting: "border-white/25 bg-transparent",
};

/**
 * The panel itself, exported so its words can be rendered and checked without a
 * browser. Everything it says comes from lib/wake.ts.
 */
export function WakePanel({ awake, elapsedSeconds, answeredMs, onCheckAgain }: WakePanelProps) {
  const stages = wakeStages(awake, elapsedSeconds, answeredMs);
  const note = wakeSlowNote(elapsedSeconds);

  return (
    <div
      data-testid="wake-panel"
      data-phase={awake ? "awake" : "starting"}
      role="status"
      aria-live="polite"
      aria-busy={!awake}
      className="w-full max-w-[430px] border border-hairline bg-panel px-7 py-7"
    >
      <div className="flex items-center justify-between gap-4">
        <span className="flex items-center gap-2 font-mono text-xs uppercase tracking-[0.18em] text-gray-400">
          <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-signal" />
          SuspensionLab
        </span>
        {/* The clock is progress the visitor can trust; a screen reader is told the
            stage changes instead, so it is not read out every second. */}
        <span aria-hidden className="font-mono text-xs tabular-nums text-gray-400">
          {formatWakeClock(elapsedSeconds)}
        </span>
      </div>

      <h1 className="mt-4 min-h-[3.25rem] font-display text-xl leading-snug text-white">
        {wakeHeadline(awake)}
      </h1>

      <div aria-hidden className="mt-1 h-[2px] w-full overflow-hidden bg-white/[0.06]">
        {awake ? <div className="h-full w-full bg-signal" /> : <div className="sl-wake-sweep h-full w-full" />}
      </div>

      <p className="mt-4 min-h-[4.25rem] text-sm leading-relaxed text-gray-300">{wakeBody(awake)}</p>

      <ol className="mt-2 space-y-2.5 border-t border-hairline pt-4">
        {stages.map((stage) => (
          <li key={stage.id} className="flex items-baseline gap-3 font-mono text-xs">
            <span
              aria-hidden
              className={`mt-[3px] h-2 w-2 shrink-0 rounded-full border ${MARKER[stage.status]}`}
            />
            <span className={stage.status === "waiting" ? "text-gray-500" : "text-gray-200"}>
              {stage.label}
            </span>
            {stage.detail && (
              <span className="ml-auto pl-3 tabular-nums text-gray-400">{stage.detail}</span>
            )}
          </li>
        ))}
      </ol>

      {/* Reserved height: the long-wait note must not push the panel around when it
          appears, and nothing below it may move when the panel resolves. */}
      <div className="mt-3 min-h-[2.5rem]">
        {note && !awake && <p className="text-xs leading-relaxed text-gray-400">{note}</p>}
      </div>

      <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-2">
        {!awake && (
          <button
            type="button"
            onClick={onCheckAgain}
            className="rounded border border-hairline px-3 py-1.5 font-mono text-xs text-gray-200 transition-colors hover:border-signal/50 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-signal"
          >
            Check again
          </button>
        )}
        {wakeShowsStatusLink(elapsedSeconds) && (
          <a
            href="/status"
            className="font-mono text-xs text-gray-400 underline decoration-white/20 underline-offset-4 hover:text-gray-200"
          >
            Service status
          </a>
        )}
      </div>
    </div>
  );
}

export default function WakeGate({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const gated = isWakeGated(pathname);
  const { phase, elapsedSeconds, answeredMs, probeNow, holdExpired } = useApiWake(gated);

  const [visible, setVisible] = useState(false);
  const [awake, setAwake] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const [epoch, setEpoch] = useState(0);
  const wasWaiting = useRef(false);

  // The panel appears only after the service has actually failed to answer, so a
  // warm visit never sees it.
  useEffect(() => {
    if (visible || !wakeGateVisible({ gated, phase })) return;
    wasWaiting.current = true;
    setVisible(true);
  }, [gated, phase, visible]);

  // Resolve: the panel switches to its answered state and the page's first loads are
  // re-run. The timers that lift the overlay live in their own effect so a re-render
  // cannot cancel them: this one re-runs on every phase change, and its cleanup would
  // otherwise clear the very timeouts that reveal the page.
  useEffect(() => {
    if (!gated || phase !== "awake" || !wasWaiting.current || awake) return;
    setAwake(true);
    setEpoch((n) => n + 1);
  }, [gated, phase, awake]);

  useEffect(() => {
    if (!awake) return;
    const fade = setTimeout(() => setLeaving(true), Math.max(0, WAKE_REVEAL_MS - 260));
    const lift = setTimeout(() => setVisible(false), WAKE_REVEAL_MS);
    return () => {
      clearTimeout(fade);
      clearTimeout(lift);
    };
  }, [awake]);

  // Out of patience: the panel leaves without ever saying the service is ready. A
  // visitor shown a page that then fails is better served than one held behind a panel
  // that will not lift.
  useEffect(() => {
    if (!holdExpired || !visible || awake) return;
    setLeaving(true);
    const lift = setTimeout(() => setVisible(false), 260);
    return () => clearTimeout(lift);
  }, [holdExpired, visible, awake]);

  return (
    <>
      {/* Remounted once when the service answers: the loads that ran while it was
          asleep are replaced by loads against a service that is up. */}
      <div className="contents" key={epoch} inert={visible ? true : undefined}>
        {children}
      </div>
      {visible && (
        <div
          data-testid="wake-overlay"
          className="fixed inset-0 z-[95] flex items-center justify-center bg-carbon px-6"
          style={{ opacity: leaving ? 0 : 1, transition: `opacity 240ms ease-out` }}
        >
          <WakePanel awake={awake} elapsedSeconds={elapsedSeconds} answeredMs={answeredMs} onCheckAgain={probeNow} />
        </div>
      )}
    </>
  );
}
