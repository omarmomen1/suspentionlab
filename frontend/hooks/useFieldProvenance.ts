"use client";

/**
 * hooks/useFieldProvenance.ts — track, per editable field, where its current
 * value came from.
 *
 * The vocabulary lives in lib/numberProvenance.ts (mirrored from
 * apexsim/truth_registry.py). Every field starts at the page's stated default
 * origin; typing into it makes it the user's own number; loading a preset or
 * seeding from the workspace vehicle records that source instead.
 */

import { useCallback, useMemo, useState } from "react";
import { NumberOrigin, assumedDefault, userInput } from "../lib/numberProvenance";

export type FieldProvenance = {
  /** Origin of the field's current value. */
  origin: (key: string) => NumberOrigin;
  /** The user typed this field. */
  markEdited: (key: string) => void;
  /** The value was seeded from the user's own record (e.g. their vehicle). */
  markFromUserRecord: (key: string, reason: string) => void;
  /** The value came from a named example (a preset, a built-in default). */
  markAssumed: (key: string, reason: string) => void;
  /** Back to the page default, after a reset. */
  reset: () => void;
};

export function useFieldProvenance(defaultReason: string): FieldProvenance {
  const [overrides, setOverrides] = useState<Record<string, NumberOrigin>>({});

  const origin = useCallback(
    (key: string): NumberOrigin => overrides[key] ?? assumedDefault(defaultReason),
    [overrides, defaultReason],
  );

  const markEdited = useCallback((key: string) => {
    setOverrides((prev) => ({ ...prev, [key]: userInput("typed on this page") }));
  }, []);

  const markFromUserRecord = useCallback((key: string, reason: string) => {
    setOverrides((prev) => ({ ...prev, [key]: userInput(reason) }));
  }, []);

  const markAssumed = useCallback((key: string, reason: string) => {
    setOverrides((prev) => ({ ...prev, [key]: assumedDefault(reason) }));
  }, []);

  const reset = useCallback(() => setOverrides({}), []);

  return useMemo(
    () => ({ origin, markEdited, markFromUserRecord, markAssumed, reset }),
    [origin, markEdited, markFromUserRecord, markAssumed, reset],
  );
}
