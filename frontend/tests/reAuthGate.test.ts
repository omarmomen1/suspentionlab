/**
 * On production a visitor whose session had expired saw the "Session expired" modal over the ordinary
 * sign-in card. Both looked usable. The modal's fields worked; the card's did nothing, because the
 * overlay swallowed every click - so someone reaching for the Sign In button they recognised got
 * silence and concluded the product was broken.
 *
 * The fix hides the page behind the modal rather than disabling it: a greyed-out second form is still
 * a second form asking the reader to choose between two identical things.
 */
import { describe, expect, it } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

import ReAuthGate from "../components/auth/ReAuthGate";

(globalThis as any).React = React;

/** The sign-in card as it stands on /auth/login: a second credential form, and a lime button. */
const signInCard = () =>
  React.createElement(
    "form",
    null,
    React.createElement("input", { id: "login-email", type: "email" }),
    React.createElement("input", { id: "login-password", type: "password" }),
    React.createElement("button", { type: "submit" }, "Sign In"),
  );

const render = (hidden: boolean) =>
  renderToStaticMarkup(React.createElement(ReAuthGate, { hidden }, signInCard()));

describe("the page behind the re-auth modal", () => {
  it("is hidden, inert and out of the accessibility tree while the modal is open", () => {
    const html = render(true);
    expect(html).toContain("inert");
    expect(html).toContain('aria-hidden="true"');
    expect(html).toContain("visibility:hidden");
  });

  it("carries the credential form inside the hidden subtree, not beside it", () => {
    const html = render(true);
    const gateEnd = html.lastIndexOf("</div>");
    const passwordAt = html.indexOf('id="login-password"');
    expect(passwordAt).toBeGreaterThan(-1);
    // The form is inside the gated element: inert and visibility both cover it.
    expect(passwordAt).toBeLessThan(gateEnd);
  });

  it("is untouched when there is no modal", () => {
    const html = render(false);
    expect(html).not.toContain("inert");
    expect(html).not.toContain("aria-hidden");
    expect(html).not.toContain("visibility:hidden");
    expect(html).toContain('id="login-password"');
  });

  it("does not add a layout box, so nothing moves when the gate is added", () => {
    // display:contents keeps the app shell's flex and grid parents seeing the same children.
    expect(render(false)).toContain('class="contents"');
  });
});
