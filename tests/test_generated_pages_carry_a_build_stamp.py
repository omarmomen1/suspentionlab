"""A generated page has to be able to say which build produced it."""
from datetime import datetime, timezone
from pathlib import Path

from scripts.page_provenance import STAMP_RE, build_stamp, stamp_page


def test_the_stamp_names_the_commit_and_the_time_in_utc():
    stamp = build_stamp(commit="4f6cf574", now=datetime(2026, 12, 12, 9, 19, 11, tzinfo=timezone.utc))
    assert stamp == "_Generated from commit 4f6cf574 at 2026-12-12T09:19:11Z._"
    assert STAMP_RE.match(stamp), "the stamp must be machine-readable, not just prose"


def test_the_stamp_lands_under_the_title(tmp_path: Path):
    page = tmp_path / "page.md"
    page.write_text("# A title\n\nBody text.\n", encoding="utf-8")
    stamp_page(page, commit="4f6cf574", now=datetime(2026, 12, 12, 9, 19, 11, tzinfo=timezone.utc))
    lines = page.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "# A title"
    assert lines[2] == "_Generated from commit 4f6cf574 at 2026-12-12T09:19:11Z._"
    assert "Body text." in page.read_text(encoding="utf-8")


def test_stamping_twice_replaces_rather_than_accumulates(tmp_path: Path):
    page = tmp_path / "page.md"
    page.write_text("# A title\n\nBody text.\n", encoding="utf-8")
    first = datetime(2026, 12, 12, 9, 19, 11, tzinfo=timezone.utc)
    second = datetime(2026, 12, 13, 7, 0, 0, tzinfo=timezone.utc)
    stamp_page(page, commit="4f6cf574", now=first)
    stamp_page(page, commit="abcdef01", now=second)
    text = page.read_text(encoding="utf-8")
    stamps = [ln for ln in text.splitlines() if STAMP_RE.match(ln)]
    assert len(stamps) == 1, stamps
    assert "abcdef01" in stamps[0] and "2026-12-13T07:00:00Z" in stamps[0]
    assert text.count("Body text.") == 1


# ---------------------------------------------------------------------------------------------
# The gate. Every test here is about failing, because a gate that cannot fail is decoration.
# ---------------------------------------------------------------------------------------------
from scripts.page_provenance import DECLARED_PAGES, UNSTAMPED_UNTIL_REGENERATED, check_pages


def test_the_gate_fails_a_page_that_exists_without_a_stamp(tmp_path: Path):
    (tmp_path / "page.md").write_text("# A title\n\nNo stamp here.\n", encoding="utf-8")
    problems = check_pages(["page.md"], root=tmp_path, allow_unstamped={})
    assert problems and "carries no build stamp" in problems[0], problems


def test_the_gate_fails_a_declared_page_that_does_not_exist(tmp_path: Path):
    problems = check_pages(["absent.md"], root=tmp_path, allow_unstamped={})
    assert problems and "does not exist" in problems[0], problems


def test_the_gate_fails_an_empty_declaration():
    problems = check_pages([], allow_unstamped={})
    assert problems and "no pages are declared" in problems[0], problems


def test_the_gate_passes_a_stamped_page(tmp_path: Path):
    page = tmp_path / "page.md"
    page.write_text("# A title\n\nBody.\n", encoding="utf-8")
    stamp_page(page, commit="4f6cf574", now=datetime(2026, 12, 12, 9, 19, 11, tzinfo=timezone.utc))
    assert check_pages(["page.md"], root=tmp_path, allow_unstamped={}) == []


def test_every_declared_page_exists_and_is_stamped_or_excused_in_writing():
    """The real list, against the real tree.

    A page with no stamp is only acceptable when it is on the allowlist, and every allowlist entry
    must name why. This is the assertion that fails when someone adds a generated page and forgets.
    """
    for rel, reason in UNSTAMPED_UNTIL_REGENERATED.items():
        assert rel in DECLARED_PAGES, f"{rel} is excused but not declared"
        assert reason.strip(), f"{rel} is excused with no reason"
    assert check_pages() == []
