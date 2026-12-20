"""The numeric-assertion gate reports two counters and fails on either declared ceiling.

bare = ungrounded + circular (charged tightly), cited = citation (bounded loosely). These tests
build synthetic records, so they do not depend on what the suite currently weighs.
"""
import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "audit" / "numeric_assertions.py"
spec = importlib.util.spec_from_file_location("numeric_assertions_under_test", SCRIPT)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def _recs(bare, cited):
    rows = [{"cls": "ungrounded", "file": "tests/a.py"} for _ in range(bare)]
    rows += [{"cls": "citation", "file": "tests/b.py"} for _ in range(cited)]
    return rows


def _page(tmp_path, *lines):
    page = tmp_path / "page.md"
    page.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return page


def test_counters_split_bare_from_cited():
    recs = _recs(3, 2) + [{"cls": "circular", "file": "tests/c.py"}]
    assert gate.two_counters(recs) == (4, 2)


def test_growth_in_one_counter_is_not_hidden_by_headroom_in_the_other(tmp_path):
    page = _page(tmp_path, "bare-literal ceiling: 5", "cited ceiling: 50")
    assert gate.check_ceiling(_recs(5, 40), page) is True
    assert gate.check_ceiling(_recs(6, 1), page) is False  # bare over, cited far under
    assert gate.check_ceiling(_recs(1, 51), page) is False  # cited over, bare far under


def test_the_combined_backstop_still_applies(tmp_path):
    page = _page(tmp_path, "ungrounded ceiling: 10")
    assert gate.check_ceiling(_recs(5, 5), page) is True
    assert gate.check_ceiling(_recs(5, 6), page) is False


def test_undeclared_counters_are_reported_not_enforced(tmp_path, capsys):
    page = _page(tmp_path, "ungrounded ceiling: 100")
    assert gate.check_ceiling(_recs(40, 40), page) is True
    out = capsys.readouterr().out
    assert "no ceiling declared" in out and "bare" in out and "cited" in out


def test_a_page_with_no_ceiling_at_all_fails(tmp_path):
    assert gate.check_ceiling(_recs(1, 1), _page(tmp_path, "nothing here")) is False
