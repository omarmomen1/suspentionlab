# What the numeric assertions in this suite actually rest on

<!-- BEGIN GENERATED TABLE -->

Measured on `e1fce7b8` on 2026-12-08 by `scripts/audit/numeric_assertions.py`.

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

## How this number changes

Owner: whoever is on the physics audit lane when a change moves the count.

The ceiling is a ratchet, not a budget. It records the best the tree has ever been, and it has
three clauses, checked by `scripts/audit/numeric_assertions.py --check-ceiling-delta <doc> <base-ref>`:

1. Ungrounded assertions (citation + circular + ungrounded) may not rise above the merge base.
2. Grounded assertions may not fall below the merge base. This is what stops a branch buying
   room for a new ungrounded assertion by deleting one that was grounded.
3. This number must equal what the branch measures. Down is automatic in the same PR that lowers
   the count; up is never automatic.

Raising it needs an entry here, in this format: date, PR, bucket, count, what the assertions are,
why they cannot be grounded yet, and the owner's sign-off. Lowering it needs no entry, only the
new number.

The gate compares against the merge base, not against master's tip, so another branch's merges
cannot turn this red. It prints the base SHA and both counts on the green path, so a reviewer can
see what was measured.

Scope: this counts numeric assertions in the Python test suite (`tests/**/*.py`). A numeric
assertion in a `.ts`/`.tsx` test is not counted yet, and one in `src/` is out of scope on purpose:
this metric is about test-time guards, where the failure mode is a test asserting a number it
cannot justify, while production literals are covered by the frozen manifests and the artifact
gate. Widening the scan to the frontend is its own change, with its own re-basing.

## The Gumroad plan change, and where its numbers come from

`tests/test_gumroad_known_products.py` is new with the change that takes a buyer's plan from the
product Gumroad verified rather than from a hand-kept id list. Its numbers are facts about Gumroad
listings, not measurements of anything in this repository, so they live in
`tests/fixtures/gumroad_known_products.json` - read from the live store on 2026-12-08 - and the
tests load them rather than quoting them. That makes each of those assertions `grounded-dataset`
rather than a literal with nothing behind it.

| number | where it comes from |
|---|---|
| the legacy Race Team & FSAE pass grants ten seats | the listing `mq3mROfA_H8Ivwux9gYzLg==`, on sale at $499 on 2026-12-08, carries ten seats. It cannot be computed from anything here: it is a store fact, and the code's `seats_per_purchase=10` for that product is a transcription of it. If the listing changes, the fixture and that constant change together, which is the point of pinning it. |
| a per-seat purchase grants the quantity it bought | Gumroad's own documentation: for a multi-seat purchase "the is_multiseat_license field will be set to true in our API response, and the value of quantity will indicate the number of seats". The tests assert the granted seats equal the quantity on the purchase they mocked, so the expected value is the input rather than a number chosen here. |
| a purchase naming no quantity grants one seat | the defensive path only, since Gumroad sends quantity on every verified purchase. One is the honest reading of a single purchase: zero would refuse a buyer who paid, and more would invent seats nobody bought. The fixture records the value and the reason beside it. |
| the stored period end is within two seconds of the requested one | a chosen band, recorded as `period_end_tolerance_seconds` in the same fixture with a note saying so. The two sides are computed on different clocks, so an exact comparison would flake; two seconds absorbs clock and rounding noise and still fails a period end that is actually wrong. It is a tolerance that admits it is a tolerance. |

None of these were made to disappear by moving a literal into a constant: each one either loads a
recorded store fact or asserts the value it was given.

## The declared ceiling

    ungrounded ceiling: 1711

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

### The one counted assertion the phase3h42 conclusion fix adds

`tests/test_phase3h42_numerical_convergence.py::test_distinction_verdict` compares the first-order
limit of the three committed residuals against 382.90 J, the limit the five-step audit measures in
`docs/phase3h_final_scientific_record.md` section 3.1. The classifier charges it to `ungrounded`
because it reads the literal and not its source: a document's number inside an assert has no bucket
of its own, and the `citation` bucket is charged to this ceiling too. It is a citation, deliberately,
and it is the only assertion this ceiling gained on 9 Dec 2026: ungrounded 1199 to 1200, total 1709
to 1710 against 1712.

Removing it from the count would mean holding the number in a name, which changes the label and not
the check: the classifier would then read the assertion as self-consistent, which is the opposite of
what it does. The honest cure is for the phase3h42 deliverable JSON to carry the five-step audit's
own figures, so the test loads them instead of quoting them and the assertion becomes
`grounded-dataset`. That waits on the licensed Stanford dataset, so this is a known ceiling on the
fix rather than the finished shape.

### The four exit-code checks this reclassifies

A shelled-out process returning 0 says the process succeeded, not that it did the right thing, so
here is what each of the four asserts beyond the exit status.

| site | what else it asserts |
| --- | --- |
| `tests/test_inline_lease_metadata_schema.py:136` `test_the_models_package_registers_the_lease_table` | **Nothing else in the test.** The assertion itself (`'inline_solve_leases' in Base.metadata.tables`) lives inside the `-c` program, so the test's only observation is the exit status and a failure reads as "returned 1" plus that program's stderr. The check is real; the channel is thin. **Follow-up:** have the program print a sentinel and assert it, as the two sites below already do. |
| `tests/test_inline_lease_metadata_schema.py:143`, `:146` `test_the_cap_refuses_a_second_solve_against_a_metadata_built_schema` | `assert "cap enforced" in capped.stdout`, which the program prints only after acquiring a lease, being refused a second one, releasing, and acquiring again. |
| `tests/test_swallowed_refusals_across_service_boundary.py:348` `test_the_hand_named_entitlement_tests_exist_and_are_collected` | `assert ENTITLEMENT_TESTS.exists()` and, for each of three node ids, `f"::{name}" in collected.stdout`: it checks that the collection output names the tests it pins, not only that pytest ran. |

### The 26 assertions that move category

These were counted when the ceiling was declared and are structural under the corrected classifier.
All 26 are exit-code comparisons; nothing else moves, and nothing about them is new.

| file:line | was | now |
|---|---|---|
| `tests/test_cloud_hardening.py:58` | ungrounded | structural |
| `tests/test_cloud_hardening.py:65` | ungrounded | structural |
| `tests/test_cloud_hardening.py:74` | ungrounded | structural |
| `tests/test_cloud_hardening.py:104` | ungrounded | structural |
| `tests/test_cloud_hardening.py:133` | ungrounded | structural |
| `tests/test_cloud_hardening.py:207` | ungrounded | structural |
| `tests/test_cloud_hardening.py:300` | ungrounded | structural |
| `tests/test_cloud_hardening.py:304` | ungrounded | structural |
| `tests/test_cloud_hardening.py:312` | ungrounded | structural |
| `tests/test_numba_cache_cpu_pin.py:61` | ungrounded | structural |
| `tests/test_numba_cache_cpu_pin.py:65` | ungrounded | structural |
| `tests/test_numba_cache_cpu_pin.py:73` | ungrounded | structural |
| `tests/test_numba_cache_cpu_pin.py:76` | ungrounded | structural |
| `tests/test_numba_cache_warm.py:65` | ungrounded | structural |
| `tests/test_numba_cache_warm.py:70` | ungrounded | structural |
| `tests/test_numba_cache_warm.py:94` | ungrounded | structural |
| `tests/test_numba_cache_warm.py:154` | ungrounded | structural |
| `tests/test_oem_wave4.py:30` | ungrounded | structural |
| `tests/test_oem_wave4.py:53` | ungrounded | structural |
| `tests/test_oem_wave8.py:44` | ungrounded | structural |
| `tests/test_oem_wave8.py:67` | citation | structural |
| `tests/test_oem_wave8.py:82` | citation | structural |
| `tests/test_secret_linter.py:188` | ungrounded | structural |
| `tests/test_secret_linter.py:220` | ungrounded | structural |
| `tests/test_validation_metrics.py:35` | ungrounded | structural |
| `tests/test_wave53_audit_log_append_only.py:52` | ungrounded | structural |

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
