"""The dataset credit shown in the app must be the harness's own wording.

CC BY-SA 4.0 attribution has to be accurate, and two hand-kept copies of a licence string
drift apart. `scripts/validation/labels.py` is the source of truth; the frontend cannot
import Python, so `frontend/components/studio/DatasetAttribution.tsx` repeats the strings
and this test fails when the two disagree. It also fails if the setup-engineering results
page stops rendering the credit.
"""
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts" / "validation"))

from labels import SCOPE_LABEL, SHARE_ALIKE_NOTE, SOURCE_LABEL  # noqa: E402

COMPONENT = REPO / "frontend" / "components" / "studio" / "DatasetAttribution.tsx"
PAGE = REPO / "frontend" / "app" / "setup-engineering" / "page.tsx"


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _constant(source: str, name: str) -> str:
    """The string value of `export const NAME = "..." + "..." ;` as the browser sees it."""
    match = re.search(rf"export const {name}\s*=\s*(.*?);\s*(?:\n|$)", source, re.DOTALL)
    assert match, f"{name} is not exported by {COMPONENT.name}"
    pieces = re.findall(r'"((?:[^"\\]|\\.)*)"', match.group(1))
    assert pieces, f"{name} has no string literal in {COMPONENT.name}"
    return "".join(pieces).replace('\\"', '"').replace("\\'", "'")


def test_component_repeats_the_harness_wording_exactly():
    source = COMPONENT.read_text(encoding="utf-8")
    assert _normalise(_constant(source, "DATASET_SCOPE_LABEL")) == _normalise(SCOPE_LABEL)
    assert _normalise(_constant(source, "DATASET_SOURCE_LABEL")) == _normalise(SOURCE_LABEL)
    assert _normalise(_constant(source, "DATASET_SHARE_ALIKE_NOTE")) == _normalise(SHARE_ALIKE_NOTE)


def test_setup_engineering_page_shows_the_credit():
    page = PAGE.read_text(encoding="utf-8")
    assert 'from "../../components/studio/DatasetAttribution"' in page
    assert "<DatasetAttribution />" in page


def test_licence_facts_the_credit_claims():
    # The credit names the licence and the DOI, so those two facts have to be in the string.
    assert "CC BY-SA 4.0" in SOURCE_LABEL
    assert "10.25740/hh613qz0317" in SOURCE_LABEL
    assert "Thunderhill" in SOURCE_LABEL
    assert "share-alike" in SHARE_ALIKE_NOTE
