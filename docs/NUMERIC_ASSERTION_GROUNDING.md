# What the numeric assertions in this suite actually rest on

<!-- BEGIN GENERATED TABLE -->

Measured on `d16b6495` on 2026-12-08 by `scripts/audit/numeric_assertions.py`.

A grounded assertion is one whose expected value is reproduced outside the code
under test, inside the test itself: a closed-form expression, a value loaded from a
data file, or plain arithmetic over the inputs. Everything else is a band, a
threshold, a recording, or a named source that nothing checks.

| class | assertions |
|---|---|
| structural | 1675 |
| echo | 545 |
| self-consistency | 1135 |
| grounded-computed | 87 |
| grounded-dataset | 114 |
| grounded-arithmetic | 19 |
| citation | 499 |
| circular | 9 |
| ungrounded | 1178 |

Test files scanned: 513. Total numeric assertions: 5261.

<!-- END GENERATED TABLE -->

## The declared ceiling

    ungrounded ceiling: 1712

What that number is: the assertions that are neither grounded nor structural. When it was
declared it read citation 501 + circular 9 + ungrounded 1202 = 1712 on `40934740`, 8 Dec 2026.

The classifier changed on 8 Dec 2026, in the pull request that grounded the six assertions which
arrived between that measurement and the commit that declared the ceiling. An exit-code comparison
(`result.returncode == 0`) was being counted as a numeric expectation. A return code is a status,
not a measurement, and this classifier has always read `status_code` as structural, so
`returncode` joins that list. That reclassifies 26 assertions which were counted when the ceiling
was declared, and the 4 that arrived afterwards. Under the corrected classifier `40934740` measures
citation 499 + circular 9 + ungrounded 1178 = 1686, and so does the tree that grounds the six.

The number above does not move. 1712 was always a cap rather than a count to hit exactly, and it is
not rewritten to match a fresh measurement - that would be the same tautology as setting the
ceiling to whatever the tree happens to weigh today.

The same pull request replaced two bounds in `tests/test_sweep_ride_frequency.py`
(`modal["f_n_u"] > 5.0` and `out["min_f_n_hz"] < 5.0`) with a comparison against the model's own
other frequency: the reported number is the sprung mode, so it must not equal the wheel-hop mode
the same parameters also report. Two constants that stood in for "these are far apart" became the
claim itself, and the ungrounded count drops by those two as well.

Why it is 1712 and not the 1711 first measured on `1fc39d47`: four PRs landed in between (#396,
#400, #393, #394) and they added 16 assertions between them. Fifteen are structural or echo, which
this ceiling does not govern. The sixteenth is
`tests/test_no_new_swallowed_refusals.py::test_the_allowlist_only_shrinks`, which asserts
`len(BASELINE) == ALLOWLISTED_SITES`; the classifier reads a length compared to a literal as
ungrounded, and that is what it is: a pin on a number the same file declares. The ceiling moves to
1712 for it, deliberately, in this commit, with that sentence as the reason.

Why a ceiling and not an exact match: the table counts assertions across 504 files, so almost any
pull request that adds or edits a test moves one of the numbers. A check that fails on that is a
check people learn to skip past. This one fails only when the tree's count goes *above* the
ceiling, which means assertions were added with nothing behind them, and its message names the
three buckets and how far over they are.

Moving the ceiling is an edit to this file, with the reason written next to the number, in the
same commit. It is never raised to turn a red run green: either the assertion gets a real
expectation behind it, or the ceiling moves deliberately and the reason says why.

The table above may lag the tree, and that is not a failure. Regenerate it with

    python3 scripts/audit/numeric_assertions.py --write-doc docs/NUMERIC_ASSERTION_GROUNDING.md

in the same commit that moves the ceiling; between those commits the table is documentation, and
the ceiling is the thing that has to be true.
