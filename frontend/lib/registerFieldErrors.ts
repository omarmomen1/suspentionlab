/**
 * Turning a refused signup into something the person can fix.
 *
 * The API used to answer a bad email or a weak password with 422 and the single
 * sentence "Invalid request payload". The register form showed that sentence in one
 * banner at the bottom, so a mistyped domain looked like a server fault and the field
 * that was wrong was never named.
 *
 * The API now names each failing field and says why in words written for the person
 * filling the form (see backend/api/validation_messages.py). This module maps that
 * answer onto the three boxes the form has, and keeps the cases that are not about a
 * field - a taken email, a rate limit, a dropped connection - as one form-level
 * sentence.
 */

export type RegisterField = "name" | "email" | "password";

/** One sentence per field, ready to render under the box it belongs to. */
export type RegisterFieldErrors = Partial<Record<RegisterField, string>>;

const FORM_FIELDS: readonly RegisterField[] = ["name", "email", "password"];

function isFormField(value: string): value is RegisterField {
  return (FORM_FIELDS as readonly string[]).includes(value);
}

/** A refused registration: what to say, and which boxes to say it under. */
export class RegisterError extends Error {
  readonly fields: RegisterFieldErrors;
  readonly status?: number;
  readonly requestId?: string;

  constructor(
    message: string,
    fields: RegisterFieldErrors = {},
    status?: number,
    requestId?: string,
  ) {
    super(message);
    this.name = "RegisterError";
    // Keeps `instanceof` working when the class is transpiled below ES2015.
    Object.setPrototypeOf(this, RegisterError.prototype);
    this.fields = fields;
    this.status = status;
    this.requestId = requestId;
  }
}

export function isRegisterError(value: unknown): value is RegisterError {
  return value instanceof RegisterError;
}

/** The field an API error entry points at, from `field` or the older `loc` shape. */
function fieldOfEntry(entry: unknown): string | null {
  if (!entry || typeof entry !== "object") return null;
  const e = entry as Record<string, unknown>;
  if (typeof e.field === "string" && e.field) return e.field;
  if (Array.isArray(e.loc)) {
    const parts = e.loc.filter((part) => typeof part === "string") as string[];
    // FastAPI prefixes the location with where the value came from.
    const trimmed = parts[0] === "body" ? parts.slice(1) : parts;
    const name = trimmed[trimmed.length - 1];
    return typeof name === "string" ? name : null;
  }
  return null;
}

function messageOfEntry(entry: unknown): string | null {
  if (!entry || typeof entry !== "object") return null;
  const e = entry as Record<string, unknown>;
  for (const key of ["msg", "message", "detail"] as const) {
    const value = e[key];
    if (typeof value === "string" && value.trim()) return value.trim();
  }
  return null;
}

/** Every per-field sentence in a problem body, keyed by the form field it belongs to. */
export function fieldErrorsFromBody(body: unknown): RegisterFieldErrors {
  const errors = (body as { errors?: unknown } | null | undefined)?.errors;
  if (!Array.isArray(errors)) return {};
  const fields: RegisterFieldErrors = {};
  for (const entry of errors) {
    const field = fieldOfEntry(entry);
    const message = messageOfEntry(entry);
    if (!field || !message || !isFormField(field)) continue;
    // First sentence per field wins: a form shows one line under a box.
    if (!fields[field]) fields[field] = message;
  }
  return fields;
}

function messageFromBody(body: unknown, fallback: string): string {
  if (body && typeof body === "object") {
    const b = body as Record<string, unknown>;
    if (typeof b.detail === "string" && b.detail.trim()) return b.detail.trim();
    if (typeof b.message === "string" && b.message.trim()) return b.message.trim();
  }
  return fallback;
}

/**
 * The error to throw for a refused registration.
 *
 * Field failures become field errors. Anything else - a taken email, a rate limit -
 * keeps the server's sentence for the form-level banner, because no single box is
 * at fault and pointing at one would be a lie.
 */
export function registerErrorFromResponse(status: number, body: unknown): RegisterError {
  const fields = fieldErrorsFromBody(body);
  const requestId =
    body && typeof body === "object" && typeof (body as { request_id?: unknown }).request_id === "string"
      ? ((body as { request_id: string }).request_id)
      : undefined;
  const fallback =
    Object.keys(fields).length > 0
      ? "Check the highlighted fields and try again."
      : "We couldn't create your account. Please try again.";
  return new RegisterError(messageFromBody(body, fallback), fields, status, requestId);
}

/** Field errors from whatever a caller caught, for a page that only has the thrown value. */
export function registerFieldErrorsFrom(error: unknown): RegisterFieldErrors {
  if (isRegisterError(error)) return error.fields;
  return {};
}


/**
 * The checks the form can make before spending a request. They mirror the backend's
 * password rules exactly, because a stricter client would refuse a password the API
 * accepts. The email address is not checked here: its rule belongs to the server's
 * validator, and a second, slightly different regex on the client would refuse
 * addresses the API allows or let through ones it refuses. The server names the email
 * problem and the sentence lands under the email box.
 */
export function validateRegisterForm(values: {
  name: string;
  email: string;
  password: string;
}): RegisterFieldErrors {
  const errors: RegisterFieldErrors = {};

  if (!values.name.trim()) {
    errors.name = "Enter your name so we know whose account this is.";
  }

  const email = values.email.trim();
  if (!email) {
    errors.email = "Enter the email address you want to sign in with.";
  }

  const password = values.password;
  if (password.length < 12) {
    errors.password = "Use at least 12 characters.";
  } else if (password.length > 128) {
    errors.password = "Use 128 characters or fewer.";
  } else if (!/[A-Z]/.test(password)) {
    errors.password = "Add at least one uppercase letter.";
  } else if (!/[a-z]/.test(password)) {
    errors.password = "Add at least one lowercase letter.";
  } else if (!/[0-9]/.test(password)) {
    errors.password = "Add at least one number.";
  } else if (!/[!@#$%^&*(),.?":{}|<>]/.test(password)) {
    errors.password = "Add at least one symbol, like ! or #.";
  }

  return errors;
}
