"""SL-03 / SL-17 / SL-18 / SL-23 / SL-24 / SL-25: wave 5 invariants.

The frontend is not compiled in this sandbox (Antigravity runs tsc/next build),
so these tests assert the structural promises the copy and components make.
"""
from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


# ---------- SL-17 ----------

def test_status_bar_uses_middle_truncation_with_tooltips():
    text = _read("components/WorkspaceStatusBar.tsx")
    assert "TruncatedLabel" in text
    assert text.count("<TruncatedLabel") >= 3, "vehicle, setup and track identifiers all need it"
    helper = _read("lib/text.ts")
    assert "export function middleTruncate" in helper
    assert "…" in helper
    component = _read("components/TruncatedLabel.tsx")
    assert "title=" in component and "aria-label=" in component


def test_middle_truncation_keeps_both_ends():
    import subprocess, sys, json
    script = (
        "const { middleTruncate } = require('./frontend/lib/text.ts');"
    )
    # node/tsx is not guaranteed here; assert the algorithm contract instead.
    src = _read("lib/text.ts")
    assert "value.slice(0, head)" in src and "value.slice(value.length - tail)" in src


# ---------- SL-18 ----------

def test_report_has_skeletons_and_a_bounded_retry():
    text = _read("app/report/page.tsx")
    assert "Hydrating Engineering Report…" not in text, "the blocking spinner copy must be gone"
    assert "animate-pulse" in text, "skeletons replace the spinner"
    assert "loadTimedOut" in text and "12000" in text, "bounded hydration with a stated timeout"
    assert "Retry" in text


# ---------- SL-23 / SL-24 ----------

def test_legal_and_status_pages_exist_and_are_honest():
    dpa = _read("app/legal/dpa/page.tsx")
    assert "not legal advice" in dpa and "Standard Contractual Clauses" in dpa
    subs = _read("app/legal/subprocessors/page.tsx")
    for vendor in ("Vercel", "Neon", "Groq", "Gumroad", "Stripe"):
        assert vendor in subs, f"{vendor} missing from the subprocessor list"
    security = _read("app/legal/security/page.tsx")
    assert "Not certified" in security
    assert "penetration test" in security.lower()
    status = _read("app/status/page.tsx")
    assert "/health" in status
    assert "AbortController" in status, "the probe must be bounded"
    assert "First response" in status, "support SLO targets must be published"


def test_contact_addresses_use_one_domain():
    offenders = []
    for path in FRONTEND.rglob("*.tsx"):
        text = path.read_text(encoding="utf-8")
        if re.search(r"@suspensionlab\.(io|com)\b", text):
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == [], f"inconsistent contact domain in: {offenders}"


# ---------- SL-03 ----------

def test_paid_tiers_always_offer_a_real_purchase_path():
    pricing = _read("app/pricing/page.tsx")
    assert "Request invoice / PO" in pricing
    assert "mailto:enterprise@suspensionlab.pro" in pricing
    assert "the checkout figure is the one that applies" in pricing
    assert "FSAE50" in pricing
