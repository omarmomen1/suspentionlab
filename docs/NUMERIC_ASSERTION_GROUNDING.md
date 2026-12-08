# What the numeric assertions in this suite actually rest on

<!-- BEGIN GENERATED TABLE -->

Measured on `40934740` on 2026-12-08 by `scripts/audit/numeric_assertions.py`.

A grounded assertion is one whose expected value is reproduced outside the code
under test, inside the test itself: a closed-form expression, a value loaded from a
data file, or plain arithmetic over the inputs. Everything else is a band, a
threshold, a recording, or a named source that nothing checks.

| class | assertions |
|---|---|
| structural | 1637 |
| echo | 544 |
| self-consistency | 1129 |
| grounded-computed | 87 |
| grounded-dataset | 115 |
| grounded-arithmetic | 19 |
| citation | 501 |
| circular | 9 |
| ungrounded | 1202 |

Test files scanned: 508. Total numeric assertions: 5243.

<!-- END GENERATED TABLE -->

## The declared ceiling

    ungrounded ceiling: 1712

What that number is: the assertions that are neither grounded nor structural. citation 501 +
circular 9 + ungrounded 1202 = 1712 on `40934740`, 8 Dec 2026.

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
