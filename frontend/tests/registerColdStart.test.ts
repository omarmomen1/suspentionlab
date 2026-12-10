/**
 * A signup that never got an answer is not a signup that was refused.
 *
 * The API is cold for the first visitor of the day: the container sleeps after fifteen
 * minutes idle and takes about a minute to answer again. Until this change the form
 * answered that with "We couldn't create your account. Please try again." - which says
 * the account was refused when nothing was refused - or, when fetch itself rejected,
 * with the browser's own "Failed to fetch".
 *
 * The sentence now has to be true for both causes, because the page cannot tell them
 * apart, and the submit button is the retry: it re-posts the same form.
 */
import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import {
  registerBannerMessage,
  registerErrorFromResponse,
  registerFieldErrorsFrom,
  REGISTER_NO_ANSWER_MESSAGE,
} from "../lib/registerFieldErrors";

const FRONTEND_ROOT = new URL("..", import.meta.url).pathname;
const readFrontend = (rel: string) => readFileSync(`${FRONTEND_ROOT}${rel}`, "utf8");

describe("a signup that never got an answer", () => {
  it("does not say the account was refused when a proxy answered for a cold API", () => {
    // Render's edge page is HTML, so the body is not a problem document and there is
    // no request id: nothing in the API answered.
    const err = registerErrorFromResponse(502, "<html><body>Application loading</body></html>");

    expect(err.message).toBe(REGISTER_NO_ANSWER_MESSAGE);
    expect(err.fields).toEqual({});
  });

  it("says the same thing when fetch never got a response at all", () => {
    expect(registerBannerMessage(new TypeError("Failed to fetch"))).toBe(REGISTER_NO_ANSWER_MESSAGE);
    expect(registerBannerMessage(new TypeError("fetch failed"))).toBe(REGISTER_NO_ANSWER_MESSAGE);
  });

  it("never sends the person to their own connection", () => {
    const wording = REGISTER_NO_ANSWER_MESSAGE.toLowerCase();
    expect(wording).not.toContain("connection");
    expect(wording).not.toContain("network");
    expect(wording).not.toContain("reload");
    expect(wording).not.toContain("offline");
  });

  it("does not claim the account was refused", () => {
    expect(REGISTER_NO_ANSWER_MESSAGE).not.toMatch(/couldn't create your account/i);
    expect(REGISTER_NO_ANSWER_MESSAGE).toMatch(/may still be starting up/i);
    expect(REGISTER_NO_ANSWER_MESSAGE).toMatch(/trying again/i);
  });
});

describe("a signup that did get an answer", () => {
  it("keeps the server's sentence for a taken email", () => {
    const taken = registerErrorFromResponse(409, {
      type: "https://api.suspensionlab.com/errors/conflict",
      status: 409,
      detail: "An account with this email already exists.",
      request_id: "0f4c1d6e-3a0e-4a5f-9d1a-2b6c8e7f0a11",
    });

    expect(registerBannerMessage(taken)).toBe("An account with this email already exists.");
  });

  it("does not turn a 500 that carries a problem document into a no-answer", () => {
    const answered = registerErrorFromResponse(500, {
      detail: "Registration failed.",
      code: "internal_error",
      request_id: "0f4c1d6e-3a0e-4a5f-9d1a-2b6c8e7f0a11",
    });

    expect(answered.message).toBe("Registration failed.");
  });

  it("still puts a refused field under its own box", () => {
    const refused = registerErrorFromResponse(422, {
      status: 422,
      detail: "Email: Finish the domain after the @.",
      request_id: "0f4c1d6e-3a0e-4a5f-9d1a-2b6c8e7f0a11",
      errors: [{ field: "email", code: "email_domain_incomplete", msg: "Finish the domain after the @." }],
    });

    expect(registerFieldErrorsFrom(refused)).toEqual({ email: "Finish the domain after the @." });
    expect(registerBannerMessage(refused)).not.toBe(REGISTER_NO_ANSWER_MESSAGE);
  });
});

describe("the auth screens are wired to those sentences", () => {
  it("the register form shows the shared banner sentence, not its own fallback", () => {
    const page = readFrontend("app/auth/register/page.tsx");

    expect(page).toContain("registerBannerMessage(err)");
    expect(page).not.toContain("We couldn't create your account. Please try again.");
  });

  it("the login form does not print a bare fetch error as a failed sign-in", () => {
    const page = readFrontend("app/auth/login/page.tsx");

    expect(page).toContain("isNetworkFailure(err)");
    expect(page).toContain("NETWORK_FAILURE_MESSAGE");
  });
});
