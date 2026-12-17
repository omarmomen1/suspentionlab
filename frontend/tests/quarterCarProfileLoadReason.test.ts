/**
 * Loading a quarter-car setup from the Garage threw `new Error()` with no message, so a refused
 * profile read reached the toast as "Could not load profile" and nothing else: the response's own
 * reason was thrown away at the point it arrived.
 *
 * The body reading itself is `problemFromResponse`, which has its own tests; this pins that the page
 * uses it here and passes the reason to the toast. It is a wiring assertion - the path only runs from
 * a `?load=` parameter in an effect, and the harness renders statically.
 */
import { describe, expect, it } from "vitest";
import fs from "node:fs";
import path from "node:path";

const page = fs.readFileSync(path.join(__dirname, "..", "app", "quarter-car", "page.tsx"), "utf8");

describe("a refused profile load keeps the reason", () => {
  it("no longer throws an empty Error", () => {
    expect(page).not.toContain("if (!r.ok) throw new Error();");
  });

  it("reads the message the response carries", () => {
    expect(page).toContain("problemFromResponse({ status: r.status }, body, \"Could not load profile\").message");
  });

  it("shows that message rather than a generic line", () => {
    expect(page).toContain('showToast(err?.message || "Could not load profile", "error")');
  });
});
