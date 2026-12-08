# What the numeric assertions in this suite actually rest on

<!-- BEGIN GENERATED TABLE -->

Measured on `1fc39d47` on 2026-12-08 by `scripts/audit/numeric_assertions.py`.

A grounded assertion is one whose expected value is reproduced outside the code
under test, inside the test itself: a closed-form expression, a value loaded from a
data file, or plain arithmetic over the inputs. Everything else is a band, a
threshold, a recording, or a named source that nothing checks.

| class | assertions |
|---|---|
| structural | 1624 |
| echo | 542 |
| self-consistency | 1129 |
| grounded-computed | 87 |
| grounded-dataset | 115 |
| grounded-arithmetic | 19 |
| citation | 501 |
| circular | 9 |
| ungrounded | 1201 |

Test files scanned: 504. Total numeric assertions: 5227.

<!-- END GENERATED TABLE -->

## The declared ceiling

    ungrounded ceiling: 1711

What that number is: the assertions that are neither grounded nor structural. citation 501 +
circular 9 + ungrounded 1201 = 1711 on `1fc39d47`, 8 Dec 2026.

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
