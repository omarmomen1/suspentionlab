/**
 * What the solver chips on /kinematics may print.
 *
 * The page kept its backend and version in state seeded with `"python_reference"` and `"3.0"`, and both
 * were truthy, so the `backendInfoError ? "unknown" : ...` fallbacks behind them could never fire: a
 * refused /kinematics/info call left the chips printing a backend and a version as though they had been
 * read. A constant that looks like a measurement is worse than a blank.
 *
 * So the decision lives here, where it can be tested without a browser: a value that was read wins, and
 * anything that was not read says "unknown".
 */

export type SolverInfoRead = {
  /** Empty or absent means the call did not return it: never a fallback backend. */
  backend?: string;
  solver_version?: string;
  cpp_loaded?: boolean;
  fallback?: boolean;
};

export type SolverChipValues = {
  backend: string;
  version: string;
  /**
   * Why the value is what it is, when that needs saying. Present only for a quota
   * refusal, where the identity is known and the app is choosing not to spend a call:
   * printing "unknown" there is both unhelpful and false.
   */
  note?: string;
};

/**
 * Why the info read failed, as far as the page can tell. A 402 is the account being out
 * of runs rather than the service being down, and the two deserve different sentences.
 */
export type SolverInfoErrorKind = "quota" | "unavailable" | null;

export const UNREAD_SOLVER = "unknown";

/**
 * The backend and version to print.
 *
 * `result` is a finished solve, whose own provenance is the most specific answer. Otherwise the values
 * come from the info read, and only if that read returned them: an empty value means "not read", never
 * "python reference".
 */
export function solverChip(
  result: { active_backend?: string | null; solver_version?: string | null } | null | undefined,
  info: SolverInfoRead | null | undefined,
  infoError: string | null | undefined,
  opts?: {
    errorKind?: SolverInfoErrorKind;
    /** The last identity that was actually read, kept across a failed read. */
    lastKnown?: SolverInfoRead | null;
  },
): SolverChipValues {
  const fromResult = (result?.active_backend || "").trim();
  const versionFromResult = (result?.solver_version || "").trim();
  if (fromResult && versionFromResult) return { backend: fromResult, version: versionFromResult };

  if (infoError) {
    // A quota refusal is not the same as a read that could not happen: the identity was
    // read before, the app knows it, and it is declining to spend a call on asking again.
    // Saying "unknown" there throws away something the page is holding.
    if (opts?.errorKind === "quota") {
      const knownBackend = (opts.lastKnown?.backend || "").trim();
      const knownVersion = (opts.lastKnown?.solver_version || "").trim();
      if (knownBackend || knownVersion) {
        return {
          backend: fromResult || knownBackend || UNREAD_SOLVER,
          version: versionFromResult || knownVersion || UNREAD_SOLVER,
          note: "last known - quota reached",
        };
      }
    }
    // Any other failed read has nothing to say, whatever the state object still holds.
    return { backend: fromResult || UNREAD_SOLVER, version: versionFromResult || UNREAD_SOLVER };
  }

  const backend = fromResult || (info?.backend || "").trim();
  const version = versionFromResult || (info?.solver_version || "").trim();
  return { backend: backend || UNREAD_SOLVER, version: version || UNREAD_SOLVER };
}
