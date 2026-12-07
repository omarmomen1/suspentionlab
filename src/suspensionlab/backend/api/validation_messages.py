"""Plain-language wording for request validation failures.

A 422 used to arrive as ``{"detail": "Invalid request payload"}`` and nothing
else a person could act on: someone who mistyped their email, or used a domain
the API refuses, had no way to know which field was wrong or why. This module
turns each pydantic error into the field it belongs to plus one sentence a
customer can act on.

What it deliberately does not do:

* It never echoes the submitted value back. Validation runs pre-auth on some
  routes, so the payload is not repeated to the caller (see the Pass B note in
  ``exceptions.py``).
* It never forwards the validator's own wording. The email validator explains a
  refusal in terms of its internal rules ("special-use or reserved name"), which
  is both jargon and a hint at what the API screens for. The refusal is stated
  in customer words instead.
* It changes no validation rule. The refusal is correct; only the explanation
  was missing.
"""
from __future__ import annotations

from typing import Any, Iterable

# Field labels a customer reads. Anything not listed falls back to the field
# name with underscores turned into spaces.
_FIELD_LABELS = {
    "email": "Email",
    "password": "Password",
    "name": "Full name",
    "token": "Reset link",
    "new_password": "New password",
    "refresh_token": "Session",
    "full_name": "Full name",
    "company": "Company",
    "team_name": "Team name",
}

# Wording for each password rule the backend enforces. Matched against the
# validator's message; the sentences are the customer-facing version of it.
_PASSWORD_RULES = (
    ("uppercase", "Add at least one uppercase letter."),
    ("lowercase", "Add at least one lowercase letter."),
    ("digit", "Add at least one number."),
    ("special character", "Add at least one symbol, like ! or #."),
)

_EMAIL_HAS_NO_AT = "Add the @ sign, for example name@company.com."
_EMAIL_DOMAIN_INCOMPLETE = (
    "Finish the domain after the @, for example name@company.com."
)
# A domain the API refuses to register on. Stated plainly, and without naming
# the rule or listing what it screens out.
_EMAIL_DOMAIN_REFUSED = (
    "This email domain can't be used for an account. "
    "Use an address on a domain that can receive mail, such as your work email."
)
_EMAIL_INVALID = "Enter a valid email address, for example name@company.com."

_GENERIC_INVALID = "This value isn't valid. Check it and try again."

# Location prefixes FastAPI puts in front of the real field name.
_LOCATION_PREFIXES = ("body", "query", "path", "header", "cookie")


def field_name(loc: Any) -> str:
    """The field a pydantic error points at, without FastAPI's location prefix.

    ``("body", "email")`` is ``"email"``; ``("body", "params", "m_s")`` is
    ``"params.m_s"``. An error that points nowhere becomes ``""``.
    """
    if not loc:
        return ""
    parts = [str(part) for part in loc]
    if parts and parts[0].lower() in _LOCATION_PREFIXES:
        parts = parts[1:]
    return ".".join(part for part in parts if part and not part.isdigit())


def field_label(field: str) -> str:
    """How the field is named in a sentence."""
    if not field:
        return "Request"
    return _FIELD_LABELS.get(field, field.replace("_", " ").replace(".", " "))


def _reason_of(err: dict) -> str:
    """The validator's own explanation, used only to pick a sentence."""
    ctx = err.get("ctx")
    reason = ""
    if isinstance(ctx, dict):
        raw = ctx.get("reason")
        if isinstance(raw, str):
            reason = raw
    if not reason:
        msg = err.get("msg")
        if isinstance(msg, str):
            reason = msg
    return reason.lower()


def _explain_email(err: dict) -> tuple[str, str]:
    reason = _reason_of(err)
    # Order matters: the validator's wording for a bad domain also contains
    # "@-sign" ("The part after the @-sign is not valid"), so the specific
    # phrases are tested before the general one.
    if "special-use" in reason or "reserved" in reason:
        return "email_domain_unusable", _EMAIL_DOMAIN_REFUSED
    if "must have an @-sign" in reason or "must have an @ sign" in reason:
        return "email_invalid", _EMAIL_HAS_NO_AT
    if "period" in reason or "domain" in reason:
        return "email_domain_incomplete", _EMAIL_DOMAIN_INCOMPLETE
    if "@" in reason:
        return "email_invalid", _EMAIL_INVALID
    return "email_invalid", _EMAIL_INVALID


def _explain_password(err: dict) -> tuple[str, str] | None:
    reason = _reason_of(err)
    for needle, sentence in _PASSWORD_RULES:
        if needle in reason:
            return f"password_missing_{needle.replace(' ', '_')}", sentence
    return None


def explain(err: dict) -> dict:
    """One pydantic error as ``{field, code, msg}``.

    ``msg`` is always a sentence a person can act on; ``code`` is a stable
    identifier a client can branch on without reading the sentence.
    """
    field = field_name(err.get("loc"))
    err_type = str(err.get("type") or "")
    ctx = err.get("ctx") if isinstance(err.get("ctx"), dict) else {}

    if err_type == "missing":
        return {
            "field": field,
            "code": "required",
            "msg": f"{field_label(field)} is required.",
        }

    if err_type == "string_too_short":
        minimum = ctx.get("min_length")
        if field == "password" and isinstance(minimum, int):
            return {
                "field": field,
                "code": "password_too_short",
                "msg": f"Use at least {minimum} characters.",
            }
        if isinstance(minimum, int):
            return {
                "field": field,
                "code": "too_short",
                "msg": f"Use at least {minimum} characters.",
            }
        return {"field": field, "code": "too_short", "msg": _GENERIC_INVALID}

    if err_type == "string_too_long":
        maximum = ctx.get("max_length")
        if isinstance(maximum, int):
            return {
                "field": field,
                "code": "too_long",
                "msg": f"Use {maximum} characters or fewer.",
            }
        return {"field": field, "code": "too_long", "msg": _GENERIC_INVALID}

    if field == "email":
        code, sentence = _explain_email(err)
        return {"field": field, "code": code, "msg": sentence}

    if field == "password":
        rule = _explain_password(err)
        if rule is not None:
            code, sentence = rule
            return {"field": field, "code": code, "msg": sentence}

    if err_type in {"value_error", "assertion_error"}:
        # A rule the route stated itself. Its message is already written for a
        # person ("Password must contain at least one uppercase letter"); strip
        # pydantic's "Value error, " prefix and keep it.
        msg = err.get("msg")
        if isinstance(msg, str) and msg.strip():
            sentence = msg.strip()
            for prefix in ("Value error, ", "Assertion failed, "):
                if sentence.startswith(prefix):
                    sentence = sentence[len(prefix):]
            if sentence and sentence[0].isalpha():
                return {
                    "field": field,
                    "code": "invalid_value",
                    "msg": sentence[0].upper() + sentence[1:],
                }

    if err_type in {"string_type", "int_type", "float_type", "bool_type", "list_type", "dict_type"}:
        return {
            "field": field,
            "code": "wrong_type",
            "msg": f"Check the format of {field_label(field).lower()}.",
        }

    if err_type in {"json_invalid", "dict_required"}:
        return {
            "field": field,
            "code": "malformed_body",
            "msg": "The request could not be read. Send it again.",
        }

    return {"field": field, "code": "invalid_value", "msg": _GENERIC_INVALID}


def explain_all(errors: Iterable[dict]) -> list[dict]:
    """Every error explained once per field, in the order they were reported.

    Two failures on one field (a password that is both short and missing a
    symbol) collapse to the first one: a form shows one sentence under a field,
    and repeating the same box twice reads as a bug.
    """
    seen: set[str] = set()
    explained: list[dict] = []
    for err in errors:
        item = explain(err)
        key = item["field"] or item["code"]
        if key in seen:
            continue
        seen.add(key)
        # Keep the machine shape a client may already parse, next to the words.
        item["type"] = str(err.get("type") or "")
        loc = err.get("loc")
        item["loc"] = [str(part) for part in loc] if loc else []
        explained.append(item)
    return explained


def summarize(explained: list[dict]) -> str:
    """The one sentence a client that only reads ``detail`` still gets.

    Field-labelled, so the reason survives even when the per-field list is
    ignored: ``Email: Finish the domain after the @, for example
    name@company.com.``
    """
    parts = []
    for item in explained:
        label = field_label(item["field"])
        parts.append(f"{label}: {item['msg']}" if item["field"] else item["msg"])
    return " ".join(parts) if parts else "Check the request and try again."
