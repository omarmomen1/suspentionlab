# What the numeric assertions in this suite actually rest on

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
