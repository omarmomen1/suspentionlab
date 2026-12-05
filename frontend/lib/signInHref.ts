/** Sign-in link that returns to the page the visitor was on. Only same-site paths are carried. */
export function signInHref(pathname: string | null | undefined): string {
  const p = typeof pathname === "string" && pathname.startsWith("/") && !pathname.startsWith("//") ? pathname : "/";
  return `/auth/login?redirect=${encodeURIComponent(p)}`;
}
