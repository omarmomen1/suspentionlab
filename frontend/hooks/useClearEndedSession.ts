"use client";

/**
 * hooks/useClearEndedSession.ts
 * Clears a page's ended-session state at the moment a session comes back, instead of
 * leaving it on screen until the next completed run.
 *
 * The page keeps its own error state (simError and the verdict derived from it), so the
 * clearing has to happen where that state lives. This hook is the one place that knows
 * when: the restore counter changes once per established session, and whatever ended
 * state is on screen at that moment is answered by it.
 */
import { useEffect, useRef } from "react";
import { useAuth } from "../contexts/AuthContext";
import { stateAfterSessionRestored } from "../lib/sessionRecovery";
import type { ApiProblem } from "../lib/apiProblem";

export function useClearEndedSession(problem: ApiProblem | null, clear: () => void): void {
  const { sessionRestoredAt } = useAuth();
  // The counter as it stood at the last render this hook looked at.
  const seen = useRef(sessionRestoredAt);
  const clearRef = useRef(clear);
  clearRef.current = clear;

  useEffect(() => {
    if (sessionRestoredAt === seen.current) return;
    seen.current = sessionRestoredAt;
    if (stateAfterSessionRestored(problem) === null && problem) clearRef.current();
  }, [sessionRestoredAt, problem]);
}
