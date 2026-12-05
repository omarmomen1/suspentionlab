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


# middleTruncate is covered by behaviour in frontend/tests/text.test.ts: both
# ends kept, the cut marked in the middle, two similar identifiers told apart,
# and never longer than the maximum it was given.


# ---------- SL-18 ----------

def test_report_has_skeletons_and_a_bounded_retry():
    text = _read("app/report/page.tsx")
    assert "Hydrating Engineering Report…" not in text, "the blocking spinner copy must be gone"
    assert "animate-pulse" in text, "skeletons replace the spinner"
    assert "loadTimedOut" in text and "12000" in text, "bounded hydration with a stated timeout"
    assert "Retry" in text


# ---------- SL-23 / SL-24 ----------

def test_status_probe_is_bounded():
    """The status page must abort its probe; an unbounded fetch hangs the page.

    The copy these pages carry is checked by rendering them in
    frontend/tests/pageHonesty.test.ts. This is the one thing on the page a
    render cannot show, because it happens in a browser timer.
    """
    status = _read("app/status/page.tsx")
    assert "/health" in status
    assert "AbortController" in status, "the probe must be bounded"


def test_contact_addresses_use_one_domain():
    offenders = []
    for path in FRONTEND.rglob("*.tsx"):
        text = path.read_text(encoding="utf-8")
        if re.search(r"@suspensionlab\.(io|com)\b", text):
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == [], f"inconsistent contact domain in: {offenders}"


# ---------- SL-03 ----------

# The pricing page's purchase path is checked by rendering it:
# frontend/tests/pageHonesty.test.ts asserts the invoice/PO button, the mailto
# target, the checkout-figure sentence and the academic code as a visitor sees
# them, and that the export tier the price includes is named.
