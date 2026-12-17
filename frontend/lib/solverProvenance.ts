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

export type SolverChipValues = { backend: string; version: string };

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
): SolverChipValues {
  const fromResult = (result?.active_backend || "").trim();
  const versionFromResult = (result?.solver_version || "").trim();
  if (fromResult && versionFromResult) return { backend: fromResult, version: versionFromResult };

  // A failed read has nothing to say, whatever the state object still holds.
  if (infoError) return { backend: fromResult || UNREAD_SOLVER, version: versionFromResult || UNREAD_SOLVER };

  const backend = fromResult || (info?.backend || "").trim();
  const version = versionFromResult || (info?.solver_version || "").trim();
  return { backend: backend || UNREAD_SOLVER, version: version || UNREAD_SOLVER };
}
