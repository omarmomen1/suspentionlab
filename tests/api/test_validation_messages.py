"""A refused signup must name the field and say why in words a person can act on.

Observed on production: POST /auth/register answered 422 with the body
``{"detail": "Invalid request payload"}`` and nothing else, so a mistyped email or a
refused domain left the person with no field to fix. These tests hold the wording and
the two things it must never do: echo the submitted value, or forward the validator's
own explanation of what it screens for.
"""
import pytest

from suspensionlab.backend.api.validation_messages import (
    explain,
    explain_all,
    field_name,
    summarize,
)


def _err(err_type: str, loc, msg: str = "", ctx: dict | None = None) -> dict:
    err = {"type": err_type, "loc": loc, "msg": msg}
    if ctx is not None:
        err["ctx"] = ctx
    return err


# ── Field names ──────────────────────────────────────────────────────────────


def test_field_name_drops_the_location_prefix():
    assert field_name(("body", "email")) == "email"
    assert field_name(("query", "page")) == "page"


def test_field_name_keeps_nested_paths():
    assert field_name(("body", "params", "m_s")) == "params.m_s"


def test_field_name_is_empty_when_the_error_points_nowhere():
    assert field_name(()) == ""
    assert field_name(None) == ""


# ── Wording ──────────────────────────────────────────────────────────────────


def test_password_below_the_minimum_names_the_rule_and_nothing_else():
    item = explain(_err("string_too_short", ("body", "password"), ctx={"min_length": 12}))
    assert item["field"] == "password"
    assert item["msg"] == "Use at least 12 characters."


def test_password_missing_a_class_says_which_class():
    item = explain(
        _err(
            "value_error",
            ("body", "password"),
            msg="Value error, Password must contain at least one uppercase letter",
        )
    )
    assert item["field"] == "password"
    assert item["msg"] == "Add at least one uppercase letter."


def test_email_without_an_at_sign_asks_for_the_at_sign():
    item = explain(
        _err(
            "value_error",
            ("body", "email"),
            msg="value is not a valid email address: An email address must have an @-sign.",
            ctx={"reason": "An email address must have an @-sign."},
        )
    )
    assert item["field"] == "email"
    assert item["msg"] == "Add the @ sign, for example name@company.com."


def test_incomplete_domain_asks_for_the_full_domain():
    item = explain(
        _err(
            "value_error",
            ("body", "email"),
            ctx={"reason": "The part after the @-sign is not valid. It should have a period."},
        )
    )
    assert item["field"] == "email"
    assert item["msg"] == "Finish the domain after the @, for example name@company.com."


def test_reserved_domain_is_refused_in_plain_words_without_naming_the_rule():
    item = explain(
        _err(
            "value_error",
            ("body", "email"),
            ctx={
                "reason": (
                    "The part after the @-sign is a special-use or reserved name that "
                    "cannot be used with email."
                )
            },
        )
    )
    assert item["field"] == "email"
    assert item["code"] == "email_domain_unusable"
    assert "can't be used for an account" in item["msg"]
    # No internal wording, and no list of what the API screens out.
    lowered = item["msg"].lower()
    for leak in ("special-use", "reserved", "validator", "invalid", ".test", ".invalid", "localhost"):
        assert leak not in lowered


def test_a_missing_field_is_named_and_called_required():
    item = explain(_err("missing", ("body", "email")))
    assert item["field"] == "email"
    assert item["msg"] == "Email is required."


def test_unknown_failures_still_get_a_sentence():
    item = explain(_err("some_future_type", ("body", "wheelbase")))
    assert item["field"] == "wheelbase"
    assert item["msg"].endswith(".")


def test_one_sentence_per_field():
    items = explain_all(
        [
            _err("string_too_short", ("body", "password"), ctx={"min_length": 12}),
            _err("value_error", ("body", "password"), msg="Value error, Password must contain at least one digit"),
            _err("value_error", ("body", "email"), ctx={"reason": "An email address must have an @-sign."}),
        ]
    )
    assert [item["field"] for item in items] == ["password", "email"]


def test_summary_labels_each_sentence_with_its_field():
    items = explain_all(
        [
            _err("value_error", ("body", "email"), ctx={"reason": "An email address must have an @-sign."}),
            _err("string_too_short", ("body", "password"), ctx={"min_length": 12}),
        ]
    )
    summary = summarize(items)
    assert summary.startswith("Email: Add the @ sign")
    assert "Password: Use at least 12 characters." in summary


# ── The endpoint itself ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_register_422_names_every_failing_field(client):
    resp = await client.post(
        "/api/v1/auth/register", json={"email": "not-an-email", "password": "x"}
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["detail"] != "Invalid request payload"
    by_field = {err["field"]: err["msg"] for err in body["errors"]}
    assert set(by_field) == {"email", "password"}
    assert by_field["email"].startswith("Add the @ sign")
    assert by_field["password"] == "Use at least 12 characters."
    # The submitted values are never echoed back, and no validator internals leak.
    assert "not-an-email" not in resp.text
    for leak in ("special-use", "Value error", '"input"', '"ctx"', "EmailStr"):
        assert leak not in resp.text


@pytest.mark.asyncio
async def test_register_refused_domain_says_so_without_listing_domains(client):
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": "someone@example.invalid", "password": "Password123!"},
    )
    assert resp.status_code == 422
    body = resp.json()
    assert [err["field"] for err in body["errors"]] == ["email"]
    message = body["errors"][0]["msg"]
    assert "This email domain can't be used for an account." in message
    assert "special-use" not in resp.text.lower()
    # Nothing about the refusal is enumerated.
    assert "example.invalid" not in resp.text


@pytest.mark.asyncio
async def test_register_weak_password_points_at_the_password_box(client):
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": "someone@company.com", "password": "password123!"},
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["errors"][0]["field"] == "password"
    assert body["errors"][0]["msg"] == "Add at least one uppercase letter."


@pytest.mark.asyncio
async def test_a_refused_signup_still_creates_no_account(client):
    """The message changed; the refusal did not."""
    weak = {"email": "someone@company.com", "password": "password123!"}
    refused = await client.post("/api/v1/auth/register", json=weak)
    assert refused.status_code == 422
    assert "token" not in refused.json()

    # The account the refused signup asked for does not exist afterwards.
    login = await client.post("/api/v1/auth/login", json=weak)
    assert login.status_code == 401
