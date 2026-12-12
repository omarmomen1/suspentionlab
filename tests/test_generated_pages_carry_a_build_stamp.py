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
