"use client";

/**
 * hooks/useApiWake.ts — asks the studio's own /api/wake whether the solver service
 * is answering, and keeps asking until it is.
 *
 * Three states, and the page treats them differently:
 *
 *   checking  the first answer has not come back. Nothing is drawn, so a warm visit
 *             (the API answers in milliseconds) never sees a waking screen at all.
 *   starting  the service has not answered. This is the state the panel renders.
 *   awake     it answered. Fired once, and the page is told through
 *             API_AWAKE_EVENT so loads that ran while it was asleep can run again.
 *
 * What each answer means — including the rule that a broken probe never holds the
 * page — is decided in lib/wake.ts (wakeReading), where it can be tested.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import {
  API_AWAKE_EVENT,
  WAKE_CLIENT_TIMEOUT_MS,
  WAKE_POLL_INTERVAL_MS,
  wakeHoldExpired,
  wakeReading,
} from "../lib/wake";

export type WakePhase = "checking" | "starting" | "awake";

export interface ApiWake {
  phase: WakePhase;
  /** Seconds since the page started asking. Frozen once the service answers. */
  elapsedSeconds: number;
  /** How long the service took to answer, in milliseconds. Null until it has. */
  answeredMs: number | null;
  /** How many questions have been asked. Shown nowhere; used by tests and /health. */
  attempts: number;
  /** Ask again now, for the panel's "Check again" control. */
  probeNow: () => void;
  /**
   * True once the panel has held the page as long as it is allowed to. The page is
   * revealed at that point without the panel ever claiming the service is ready.
   */
  holdExpired: boolean;
}

export function useApiWake(enabled: boolean): ApiWake {
  const [phase, setPhase] = useState<WakePhase>("checking");
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [answeredMs, setAnsweredMs] = useState<number | null>(null);
  const [attempts, setAttempts] = useState(0);
  const [holdExpired, setHoldExpired] = useState(false);

  const startedAtRef = useRef<number>(Date.now());
  const awakeRef = useRef(false);
  const failuresRef = useRef(0);
  const inFlightRef = useRef(false);
  const pollTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const aliveRef = useRef(true);

  const clearPoll = useCallback(() => {
    if (pollTimerRef.current) {
      clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  const ask = useCallback(() => {
    if (inFlightRef.current || awakeRef.current) return;
    inFlightRef.current = true;
    setAttempts((n) => n + 1);

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), WAKE_CLIENT_TIMEOUT_MS);

    const next = (status: number | null, body: unknown) => {
      const reading = wakeReading({ status, body, failuresBefore: failuresRef.current });
      failuresRef.current = reading.failures;
      if (reading.state === "awake") {
        awakeRef.current = true;
        clearPoll();
        setAnsweredMs(reading.answeredMs);
        setPhase("awake");
        if (typeof window !== "undefined") window.dispatchEvent(new Event(API_AWAKE_EVENT));
        return;
      }
      setPhase("starting");
      pollTimerRef.current = setTimeout(ask, WAKE_POLL_INTERVAL_MS);
    };

    void (async () => {
      try {
        // eslint-disable-next-line no-restricted-syntax -- /api/wake is a route of this
        // studio, not an API call: apiFetch() would rewrite it through
        // NEXT_PUBLIC_API_URL and carry credentials a readiness probe must not send.
        const res = await fetch("/api/wake", {
          cache: "no-store",
          signal: controller.signal,
          headers: { accept: "application/json" },
        });
        const body = res.ok ? await res.json().catch(() => null) : null;
        if (!aliveRef.current) return;
        next(res.status, body);
      } catch {
        // The studio itself did not answer (a restart, a dropped connection). Same
        // rule as a refusing status: try twice, then get out of the way.
        if (aliveRef.current) next(null, null);
      } finally {
        clearTimeout(timer);
        inFlightRef.current = false;
      }
    })();
  }, [clearPoll]);

  const probeNow = useCallback(() => {
    if (awakeRef.current) return;
    clearPoll();
    failuresRef.current = 0;
    ask();
  }, [ask, clearPoll]);

  useEffect(() => {
    aliveRef.current = true;
    if (!enabled) {
      return () => {
        aliveRef.current = false;
      };
    }
    startedAtRef.current = Date.now();
    ask();
    return () => {
      aliveRef.current = false;
      clearPoll();
    };
    // One probe cycle per mount: ask() is stable, and re-running it on every render
    // would multiply the polls.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled]);

  // A one-second clock, so the visitor can see that time is passing rather than
  // guessing whether anything is happening. It stops the moment the service answers.
  useEffect(() => {
    if (!enabled || phase === "awake") return;
    const id = setInterval(() => {
      const seconds = Math.max(0, Math.floor((Date.now() - startedAtRef.current) / 1000));
      setElapsedSeconds(seconds);
      if (wakeHoldExpired(seconds)) {
        // Out of patience: stop asking and let the page speak for itself.
        clearPoll();
        setHoldExpired(true);
      }
    }, 1000);
    return () => clearInterval(id);
  }, [enabled, phase, clearPoll]);

  return { phase, elapsedSeconds, answeredMs, attempts, probeNow, holdExpired };
}
