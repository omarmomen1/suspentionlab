"""The page ledger must cover every studio page and must not overclaim.

`frontend/lib/pageProvenance.json` says what backs the numbers on each studio page, and the app
renders it as a strip under the page title. These tests keep the ledger honest in the two ways a
document like this goes wrong: a page appears with no entry, or an entry claims a check it does
not name.
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts" / "validation"))

import page_ledger  # noqa: E402


def test_every_studio_page_has_an_entry_and_every_entry_has_a_page():
    problems = page_ledger.check()
    assert problems == [], "\n".join(problems)


def test_the_document_is_generated_from_the_registry():
    """A hand-edited ledger would be a second claim; it has to be the generated one."""
    assert page_ledger.LEDGER.read_text(encoding="utf-8") == page_ledger.render()


def test_a_measured_page_names_a_check():
    """The word 'measured' is only allowed where the entry says what it was measured against."""
    for page_id, entry in page_ledger.load().items():
        if entry["verdict"] == "measured":
            assert entry["basis"], f"{page_id} says measured and names no check"


def test_an_assumed_page_names_what_is_assumed():
    for page_id, entry in page_ledger.load().items():
        if entry["verdict"] == "assumed":
            assert entry["assumed"], f"{page_id} says assumed and names nothing"
            assert entry["gap"], f"{page_id} says assumed and names no gap-closing measurement"
