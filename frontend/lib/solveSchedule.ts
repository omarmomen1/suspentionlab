/**
 * When a studio page is allowed to spend a solver run.
 *
 * These pages used to solve on mount and again on a 250-300 ms debounce after
 * every input change. A mount solve is paid before the workspace vehicle has
 * been seeded, so its result is superseded a moment later; a short debounce
 * fires one run per slider tick. Every run costs backend CPU and the deployment
 * runs inside a fixed CPU allowance, so the trigger policy lives here instead of
 * being repeated as a literal in three pages.
 *
 * Nothing in this module starts a timer on its own: a page spends a run only
 * when it asks for one.
 */

export type StudioPage = "handling" | "kinematics" | "setup-sensitivity";

/** Long enough that a slider drag collapses into a single run. */
export const SOLVE_DEBOUNCE_MS = 1500;

export interface SolvePolicy {
  /** Does the page solve by itself on first mount? */
  onMount: boolean;
  /** Delay between an input change and the run it triggers, in milliseconds. */
  debounceMs: number;
}

const POLICY: Record<StudioPage, SolvePolicy> = {
  // Handling seeds the workspace vehicle a tick after mount, so a mount run is
  // paid on the default car and replaced. "Solve Handling" starts it.
  // An edit does not start a run either: the page marks the results as behind the
  // inputs and waits for the button, because re-solving while someone is still typing
  // is the app's decision and must not spend their trial. `debounceMs` is therefore
  // unused by that page and kept only so the policy shape stays uniform.
  handling: { onMount: false, debounceMs: SOLVE_DEBOUNCE_MS },
  // Kinematics does not solve on mount either. Opening a page is not a request to run a
  // sweep, and a run spent there is spent before the customer has asked for anything; a
  // free mount solve is worse, because then loading the page is an unmetered solver path.
  // The page opens unsolved and "Recompute Sweep" is the press that spends the run.
  // `debounceMs` is unused for the same reason as handling: an edit marks the sweep out
  // of date and does not solve it.
  kinematics: { onMount: false, debounceMs: SOLVE_DEBOUNCE_MS },
  // Setup sensitivity is a request per slider position, so it waits for the
  // button or the first input change.
  "setup-sensitivity": { onMount: false, debounceMs: SOLVE_DEBOUNCE_MS },
};

export function solvePolicy(page: StudioPage): SolvePolicy {
  return POLICY[page];
}

export function solveOnMount(page: StudioPage): boolean {
  return solvePolicy(page).onMount;
}

export function solveDebounceMs(page: StudioPage): number {
  return solvePolicy(page).debounceMs;
}

export interface DebouncedRunner {
  /** Queue one run, replacing any run already queued. */
  schedule: () => void;
  /** Drop a queued run. */
  cancel: () => void;
  /** Is a run queued? */
  isPending: () => boolean;
}

/**
 * A single trailing-edge timer: schedule() many times in a row and the run
 * happens once, delayMs after the last call.
 */
export function createDebouncedRunner(
  run: () => void,
  delayMs: number = SOLVE_DEBOUNCE_MS,
): DebouncedRunner {
  let timer: ReturnType<typeof setTimeout> | null = null;

  const cancel = () => {
    if (timer !== null) {
      clearTimeout(timer);
      timer = null;
    }
  };

  return {
    schedule() {
      cancel();
      timer = setTimeout(() => {
        timer = null;
        run();
      }, delayMs);
    },
    cancel,
    isPending: () => timer !== null,
  };
}

/** Stable key for the inputs that trigger a debounced run. */
export function solveInputKey(values: readonly unknown[]): string {
  return JSON.stringify(values);
}

export interface SolveBaseline {
  /** Record the inputs the screen already agrees with (page defaults or a seeded car). */
  set: (key: string) => void;
  has: () => boolean;
  /**
   * Should an input change schedule a run? False while the inputs still equal
   * the recorded baseline: that is the page being seeded, not the user editing.
   * The first real change clears the baseline, so later edits always solve.
   */
  shouldSolve: (key: string) => boolean;
}

export function createSolveBaseline(): SolveBaseline {
  let baseline: string | null = null;
  return {
    set(key) {
      baseline = key;
    },
    has: () => baseline !== null,
    shouldSolve(key) {
      if (baseline !== null && key === baseline) return false;
      baseline = null;
      return true;
    },
  };
}

export interface AdoptedInputsGate {
  /** Record that the page is adopting inputs: opening, or following the workspace car. */
  adopt: () => void;
  /** True when this change is the user's own and may start a run. */
  allowRun: () => boolean;
}

/**
 * A page opens by adopting its inputs, not by solving them, and it adopts them again
 * every time the workspace vehicle or setup changes underneath it.
 *
 * `solveOnMount` alone was not enough on /setup-sensitivity. The page skipped its first
 * render and then the effect that follows the workspace called setSetup, which is a
 * state change like any other, so the change effect queued a run and the page spent a
 * trial run before anyone touched a control. Counting the adoptions rather than
 * assuming one happens first means the change effect that follows an adoption starts
 * nothing, whichever order React runs the two effects in.
 */
export function createAdoptedInputsGate(): AdoptedInputsGate {
  let pending = 1; // opening the page adopts its inputs; it never solves them
  return {
    adopt() {
      pending += 1;
    },
    allowRun() {
      if (pending > 0) {
        pending -= 1;
        return false;
      }
      return true;
    },
  };
}
