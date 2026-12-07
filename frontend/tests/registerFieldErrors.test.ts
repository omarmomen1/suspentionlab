/**
 * A refused signup has to be correctable.
 *
 * Production answered a bad email with 422 and "Invalid request payload" and the form
 * printed that one sentence in a banner. These tests hold the replacement: the API's
 * per-field sentence lands under the box it belongs to, and a refusal that is not
 * about a field keeps its own sentence for the banner.
 */
import { describe, it, expect } from "vitest";
import {
  fieldErrorsFromBody,
  isRegisterError,
  registerErrorFromResponse,
  registerFieldErrorsFrom,
  validateRegisterForm,
} from "../lib/registerFieldErrors";

const problem = (errors: unknown[], detail = "Email: Finish the domain after the @.") => ({
  type: "https://api.suspensionlab.com/errors/validation_error",
  title: "Validation Error",
  status: 422,
  detail,
  errors,
  request_id: "0f4c1d6e-3a0e-4a5f-9d1a-2b6c8e7f0a11",
});

describe("fieldErrorsFromBody", () => {
  it("puts each sentence on its own field", () => {
    const fields = fieldErrorsFromBody(
      problem([
        { field: "email", code: "email_domain_incomplete", msg: "Finish the domain after the @." },
        { field: "password", code: "password_too_short", msg: "Use at least 12 characters." },
      ]),
    );
    expect(fields).toEqual({
      email: "Finish the domain after the @.",
      password: "Use at least 12 characters.",
    });
  });

  it("reads the older loc shape when a response has no field key", () => {
    const fields = fieldErrorsFromBody(problem([{ loc: ["body", "email"], msg: "Add the @ sign." }]));
    expect(fields.email).toBe("Add the @ sign.");
  });

  it("keeps one sentence per field", () => {
    const fields = fieldErrorsFromBody(
      problem([
        { field: "password", msg: "Use at least 12 characters." },
        { field: "password", msg: "Add at least one uppercase letter." },
      ]),
    );
    expect(fields.password).toBe("Use at least 12 characters.");
  });

  it("ignores fields the form does not have", () => {
    const fields = fieldErrorsFromBody(problem([{ field: "refresh_token", msg: "Session expired." }]));
    expect(fields).toEqual({});
  });

  it("survives a body that is not a problem document", () => {
    expect(fieldErrorsFromBody(null)).toEqual({});
    expect(fieldErrorsFromBody("<html>502 Bad Gateway</html>")).toEqual({});
  });
});

describe("registerErrorFromResponse", () => {
  it("carries the field errors and the server's request id", () => {
    const err = registerErrorFromResponse(
      422,
      problem([{ field: "email", msg: "This email domain can't be used for an account." }]),
    );
    expect(isRegisterError(err)).toBe(true);
    expect(err.fields.email).toBe("This email domain can't be used for an account.");
    expect(err.status).toBe(422);
    expect(err.requestId).toBe("0f4c1d6e-3a0e-4a5f-9d1a-2b6c8e7f0a11");
  });

  it("keeps a taken-email refusal as a form-level sentence, not a field error", () => {
    // The 409 is deliberately generic (anti-enumeration): it names no field, so the
    // form must not point at one.
    const err = registerErrorFromResponse(409, {
      detail: "Registration could not be completed. If you already have an account, sign in or use password reset.",
    });
    expect(err.fields).toEqual({});
    expect(err.message).toContain("already have an account");
  });

  it("still says something useful when the body is empty", () => {
    const err = registerErrorFromResponse(500, null);
    expect(err.message.length).toBeGreaterThan(0);
    expect(err.fields).toEqual({});
  });
});

describe("registerFieldErrorsFrom", () => {
  it("returns the fields of a thrown RegisterError", () => {
    const err = registerErrorFromResponse(422, problem([{ field: "password", msg: "Use at least 12 characters." }]));
    expect(registerFieldErrorsFrom(err)).toEqual({ password: "Use at least 12 characters." });
  });

  it("returns nothing for an unrelated failure", () => {
    expect(registerFieldErrorsFrom(new Error("network down"))).toEqual({});
    expect(registerFieldErrorsFrom(undefined)).toEqual({});
  });
});

describe("validateRegisterForm", () => {
  const good = { name: "Omar", email: "omar@company.com", password: "Password123!" };

  it("accepts a complete form", () => {
    expect(validateRegisterForm(good)).toEqual({});
  });

  it("names the field for each rule it can check", () => {
    expect(validateRegisterForm({ ...good, name: "  " }).name).toBeTruthy();
    expect(validateRegisterForm({ ...good, email: "" }).email).toBeTruthy();
    expect(validateRegisterForm({ ...good, password: "short" }).password).toBe("Use at least 12 characters.");
    expect(validateRegisterForm({ ...good, password: "password123!" }).password).toBe("Add at least one uppercase letter.");
    expect(validateRegisterForm({ ...good, password: "PASSWORD123!" }).password).toBe("Add at least one lowercase letter.");
    expect(validateRegisterForm({ ...good, password: "Password!!!!" }).password).toBe("Add at least one number.");
    expect(validateRegisterForm({ ...good, password: "Password1234" }).password).toBe("Add at least one symbol, like ! or #.");
    expect(validateRegisterForm({ ...good, password: "A1!" + "a".repeat(126) }).password).toBe("Use 128 characters or fewer.");
  });

  it("leaves the email's validity to the server", () => {
    // The server owns the email rule; a second client-side regex would refuse
    // addresses the API accepts or let through ones it refuses.
    expect(validateRegisterForm({ ...good, email: "omar@gmail" }).email).toBeUndefined();
  });
});
