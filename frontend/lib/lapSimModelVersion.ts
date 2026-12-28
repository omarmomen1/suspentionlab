/**
 * The model version the server reported, or null when it reported none.
 *
 * The page used to fall back to the string "ApexSim-Contract" whenever the response carried no
 * model_version, which put a badge naming a contract no document in this repository defines next to
 * the CONVERGED pill. A name invented at the point of display is a claim about the run, so this
 * returns nothing rather than a plausible-looking default and lets the page say what it does not
 * know.
 */
export function modelVersionLabel(sent: string | null | undefined): string | null {
  if (typeof sent !== "string") return null;
  const value = sent.trim();
  return value.length > 0 ? value : null;
}
