/**
 * What the sign-in page should do when it loads.
 *
 * The middleware used to bounce anyone holding a signature-valid token away from
 * /auth/login. It cannot check revocation (that is a backend fact), so a revoked but
 * unexpired cookie bounced the user off the one page that could fix their session, and
 * the app route behind it then failed with a solver error.
 *
 * The page decides from a real answer instead: /auth/me. The middleware now renders it.
 *
 *   enter  the server still knows this session: go to the page the visitor asked for
 *   clear  the server refused the cookie it was sent (revoked / expired / invalid):
 *          drop the dead cookies through the existing clear-cookie route, stay here
 *   form   no session, or the check did not answer: show the form, change nothing
 */
export type LoginPageAction = "enter" | "clear" | "form";

const REFUSED_CODES = new Set([
  "token_revoked",
  "token_expired",
  "token_invalid",
  "invalid_api_key",
]);

/** The codes the API uses when it refused the credentials it was given. */
export function credentialsWereRefused(body: unknown): boolean {
  if (!body || typeof body !== "object") return false;
  const b = body as Record<string, unknown>;
  const code =
    typeof b.code === "string"
      ? b.code
      : typeof b.type === "string"
        ? b.type.split("/").filter(Boolean).pop()
        : undefined;
  return typeof code === "string" && REFUSED_CODES.has(code);
}

export function loginPageAction(me: { ok: boolean; status: number }, body: unknown): LoginPageAction {
  if (me.ok) return "enter";
  if (credentialsWereRefused(body)) return "clear";
  return "form";
}
