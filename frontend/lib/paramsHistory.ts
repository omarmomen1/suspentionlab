/**
 * lib/paramsHistory.ts — undo and redo over one page's parameter object.
 *
 * The studio pages each hold their parameters in plain state, and the shell's Undo and
 * Redo buttons had nothing behind them on the quarter-car page: the buttons were
 * disabled, so a click did nothing at all. This is the stack they drive, kept pure so
 * the behaviour can be asserted without a browser.
 *
 * Two rules the pages depend on:
 *  - a value that did not change is not a step, so pressing Undo after a no-op edit
 *    does not appear to do nothing;
 *  - undo and redo move the cursor, they do not append, so undo then redo returns the
 *    value you started from instead of growing the stack.
 */

export interface ParamsHistory<T> {
  stack: T[];
  index: number;
}

export const HISTORY_LIMIT = 50;

const same = (a: unknown, b: unknown): boolean => {
  try {
    return JSON.stringify(a) === JSON.stringify(b);
  } catch {
    return a === b;
  }
};

export function createHistory<T>(initial: T): ParamsHistory<T> {
  return { stack: [initial], index: 0 };
}

export function currentValue<T>(h: ParamsHistory<T>): T {
  return h.stack[h.index];
}

export function canUndo<T>(h: ParamsHistory<T>): boolean {
  return h.index > 0;
}

export function canRedo<T>(h: ParamsHistory<T>): boolean {
  return h.index < h.stack.length - 1;
}

/** Record a new value. An unchanged value, or one reached by undo/redo, is not a step. */
export function pushHistory<T>(h: ParamsHistory<T>, next: T): ParamsHistory<T> {
  if (same(currentValue(h), next)) return h;
  const stack = [...h.stack.slice(0, h.index + 1), next].slice(-HISTORY_LIMIT);
  return { stack, index: stack.length - 1 };
}

/** Step back one value. At the oldest value this is a no-op, not an error. */
export function undoHistory<T>(h: ParamsHistory<T>): ParamsHistory<T> {
  return h.index > 0 ? { ...h, index: h.index - 1 } : h;
}

/** Step forward one value. At the newest value this is a no-op. */
export function redoHistory<T>(h: ParamsHistory<T>): ParamsHistory<T> {
  return h.index < h.stack.length - 1 ? { ...h, index: h.index + 1 } : h;
}

/** Replace the value at the cursor without adding a step (a reset to defaults is one). */
export function replaceHistory<T>(h: ParamsHistory<T>, next: T): ParamsHistory<T> {
  const stack = [...h.stack];
  stack[h.index] = next;
  return { stack, index: h.index };
}
