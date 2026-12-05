"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { createBatchGuard, type BatchGuard, type RunOutcome } from "./batchRunControl";

export interface BatchRunControl {
  /** True when the page may call the API now. False means a batch is already in flight or cooling down. */
  tryStart(): boolean;
  /** Call when the request settles. "failed" releases the guard without a cooldown. */
  finish(outcome?: RunOutcome): void;
  /** Milliseconds left in the cooldown; the button counts this out so the wait is visible. */
  cooldownRemainingMs: number;
}

/**
 * One guard per page instance. The countdown is state so the Run button can say
 * how long is left instead of going quietly dead.
 */
export function useBatchRunControl(cooldownMs: number): BatchRunControl {
  const guardRef = useRef<BatchGuard | null>(null);
  if (guardRef.current === null) {
    guardRef.current = createBatchGuard({ cooldownMs });
  }
  const guard = guardRef.current;
  const [cooldownRemainingMs, setCooldownRemainingMs] = useState(0);

  useEffect(() => {
    if (cooldownRemainingMs <= 0) return;
    const timer = setTimeout(() => setCooldownRemainingMs(guard.cooldownRemainingMs()), 500);
    return () => clearTimeout(timer);
  }, [cooldownRemainingMs, guard]);

  const tryStart = useCallback(() => {
    const decision = guard.tryStart();
    if (!decision.ok) {
      setCooldownRemainingMs(decision.reason === "cooldown" ? decision.retryInMs : 0);
      return false;
    }
    setCooldownRemainingMs(0);
    return true;
  }, [guard]);

  const finish = useCallback(
    (outcome: RunOutcome = "completed") => {
      guard.finish(outcome);
      setCooldownRemainingMs(guard.cooldownRemainingMs());
    },
    [guard],
  );

  return { tryStart, finish, cooldownRemainingMs };
}
