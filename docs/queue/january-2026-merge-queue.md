# January 2026 merge queue

**State as of 12:20 EET, 17 December 2026.** Master is `b56a7eda` (#793 merged this morning); both
services are deployed on it (studio `built_at 2026-12-17T07:16:41Z`, API `build_time 07:16:24Z`).
Meter **491 of 500**, 9 minutes left. #793 was the day's one merge. #574 was rebased, checked and
**held** rather than spending the last of December's minutes on a guard fix that can wait. Four
more branches were pushed and opened during the day (#797, #798, #799, #800) and none merged.

**Why nothing merges until January:** the December Render pipeline allowance is spent -
**491 of 500 minutes**, 9 left, and it resets at the start of January. A merge costs two builds
(API and Studio, roughly 1-3 minutes each). Pushing a branch costs nothing: GitHub Actions is
free on this public repository, and no workflow deploys to Render, which deploys on commits to
master itself.

## Priority change: #795 goes first

**#795 `fix/damper-anomaly-unit-ranking-and-bound`** (`cdac4839`) outranks everything else in this
queue, including #793. /digital-twin was publishing a physical impossibility - five damper impacts
in the first 50 ms at 3.74 to 17.04 m/s - because the demo's 25 mm/s sine was being read as metres
per second. The correlation page carried the twin of that guess. A customer can see this.

## Merge order

1. **#795** `fix/damper-anomaly-unit-ranking-and-bound` - `cdac4839`. First, because a live page is
   publishing a physical impossibility. This order stands: nothing has overtaken it, and a guard
   fix that unblocks a future action does not jump a defect a customer can see.
2. **#799** `fix/auto-tune-ruled-objective-and-best-point` - `c11c95a8`, then **#800**
   `fix/autotune-damper-flat-region` - **`9bbe117e`** (force-pushed on 17 Dec; the commit's parent is
   `c11c95a8`, so it does not descend from the head it replaced). Stacked: #800's base branch IS
   #799's branch, so #799 merges first. They are second because the live Auto-Tune returns a damper
   value with no caveat at all: the identification dict and the `autotune-damper-note` testid exist
   only on `c11c95a8`, and master has neither, so a buyer reads an optimised damper with nothing
   saying the objective cannot tell dampers apart. That is the nothing-hidden rule unkept on a page
   people read, which outranks a guard fix.

   State of the two, as measured rather than described. **#799 is red** on `report-is-current` at
   1716 against 1712: four ungrounded assertions the branch's own test edits introduce, two of them
   in `tests/test_autotune_ruled_statuses.py`. The ceiling stays at 1712 and
   `docs/NUMERIC_ASSERTION_GROUNDING.md` is not this lane's to edit; the classification is with the
   main auditor that owns the grounding standard, and a ceiling raised to admit four new assertions
   is the failure the ceiling exists to prevent. If it grounds them the count falls and #799 goes
   green on its own; if it rules them structural the table changes on its authority.

   **#800 at `9bbe117e` is green on that job**: 1712 against 1712 by running the counter, 21 tests
   across the six autotune suites, the quarter-car frontend test 9 of 9. Its body was issued once, on
   this head, after three rounds of checking claims against the code: the parse-worker request, a
   2227 that the code reports as 727, and a sentence promising the damper fields on every status
   including failed, which a failed run does not return. It cannot merge before #799 does.

   #799 is 80 commits behind master and gets rebased when the window opens, not before.

3. **#804** `fix/numeric-assertion-delta-gate` - `98df4c04`, opened 17 December. A CI gate
   change, not a claim: the ceiling becomes a delta against the merge base with three clauses,
   so a PR is judged on what it adds rather than on the whole tree against a fixed wall. It
   sits near the front because it governs how everything behind it is judged, and behind
   #795 and #799/#800 because those are buyer-visible defects. The gate was probed rather
   than trusted: one committed ungrounded assertion makes it exit 1 and name the file.

   **The ceiling change is not certified here.** The counter is not reproducible locally: three
   fresh checkouts of the same commit `b56a7eda` gave 1711, 1712 and 1717 depending on which
   scanner copy was in the tree. That is an inconsistency, not a range, and nothing in this
   document should be read as agreement with the 1711 the gate printed. CI's `report-is-current`
   on `98df4c04` decides it. If CI measures 1712 rather than 1711, the 1712 to 1711 change comes
   out of this PR, the number goes back to what CI measures, and the body stops claiming the third
   clause caught a drift on its first run. The non-determinism itself is with the auditor, which
   owns the counter.

4. **#802** `fix/tire-provenance-label` - `50a0faa8`, opened 17 December. The tyre model's
   provenance record claimed a published Pacejka set that the coefficients are not: nominal
   load 4000 N against the published 4850, pCy1 1.30 against 1.3507, pDy2 -0.10 against
   -0.18033, with the origin recorded nowhere. Both defaults now say the origin is not
   recorded. Placed high because of reach: an exported report that names a false source leaves the
   building with his name on it and is read by someone else without him in the room, while a
   disclosure sentence on a page is seen by whoever visits. Same defect class as the lap-sim
   disclosure, different reach, and reach decides the order. It has not been through CI yet, so it
   is not ready either.

   **#803** `fix/provenance-records` - `eab8a22a` - is the written half of the same finding and takes
   no position of its own: it merges beside #802. Records only, two docs, no code. It writes down
   three provenance limits that were being rediscovered - k_delta 0.000451 is a recorded constant
   whose fit is not in the repo, the tyre calibration base is 15.0 in the product and 20.0 in the
   phase3c audit scripts so a factor on 20.0 needs 0.75 before it meets the product, and data/ was
   never in the repository at all. `docs/phase3c1_calibration_provenance.md` is hash-pinned and is
   untouched, which is the point: a pin that goes red because someone added an honest sentence
   teaches everyone to read a red integrity check as noise.

5. **#797** `fix/lap-sim-states-what-its-time-is` - `2891c023`, opened 17 December. The reference
   card states what this run's lap is against the published reference and says why a quasi-steady
   model is expected to be optimistic; the disclosure names the flat-track assumption and its
   direction and quotes no figure, because the old 3-4 second band was two errors cancelling rather
   than a measurement. Unmerged: CI decides, and it is not spending a merge today.
6. **#574** `drift-guard/allow-dead-table-removal` - **`239d9a1a`**, rebased onto `b56a7eda` and
   ready, first of the guard work. The rebase was done on 17 December so that the first window
   after the reset lands it without doing the work again. CI on `239d9a1a` is green apart from the
   two inherited reds: `Measured data: 23 known (13 unclassified), 3 new` failed, and the
   quarantined legacy Playwright tail was still running when this was written, which is
   non-blocking either way. Every other job was green, including Frontend Lint + Build. The head it
   replaces, `94e49984`, had been rebased on the night of 16 December and was six commits behind.
7. **#791** `fix/one-assumed-tyre-set` - `3e60a47`, then **#796** `fix/steer-compliance-term` -
   `60534f12`. They are stacked: #796's base branch IS #791's branch, so #796 cannot merge first.
   #791 is currently red on the numeric ceiling and needs its four assertions grounded before either
   can land.
8. **#784** `fix/claims-row-names-the-measured-data` - `5ca85c54`
9. **#785** `fix/golf-replay-prints-its-configuration` - `7c550c1f`
10. **#789** `fix/handling-yaw-reading-provenance` - `213cd985`
11. **#790** `validation/giulia-reference-dataset` - `dc21233f`
12. **#792** `docs/text-reading-tests-cannot-see-a-parse-error` - `fd4e91a2`
13. **#794** `docs/january-merge-queue` - this document
14. **#798** `fix/failure-is-not-a-result` - `b18258fa`, opened 17 December. Two failure paths were
    reporting a number where there was no number: parameter identification invented a covariance
    that put every parameter at exactly 5 percent standard error and under the identifiability
    threshold, and the kinematics sensitivity matrix substituted rows of zeros that read as measured
    zeros. Both now report null with a stated reason and a new `UNCERTAINTY_UNDETERMINED` state.
15. **#793** `guard/every-page-file-must-parse` - **MERGED** `b56a7eda` on 17 Dec, both services
    verified on it.

Anything based on `4f2fc552` needs a rebase onto whatever master is by then; the merge commits to
avoid are `ad47ab62` (broken frontend build, repaired in `9eee3d0e`) and anything older than
`9eee3d0e`. Master is `b56a7eda`.

## Owed on the auditor's branch: the printed damper must be inside the region

Found while reviewing #800, ruled on by Main, and deliberately not patched in the queue lane,
because the auditor's branch owns the wording.

The flat-region sweep holds the spring at the returned value and scores an 11-point grid on the
damper. The best grid point need not be the value the optimiser returned, so the page can print a
damper that sits outside the interval the sentence beside it describes: on the synthetic surface in
`tests/test_autotune_ruled_statuses.py` the returned value is 2050 and the reported region is 2227
to 2227, while the sentence says "the damper value returned is the objective's choice inside that
region". That is the same class of falsehood as the 3-4 second band: a sentence asserting something
the code does not do.

The ruling: the number the page shows must always be inside the region the page describes.

- Wide region: report the region's midpoint as the damper, and say it is the middle of the interval,
  chosen rather than optimised.
- Single value: report that value.

The optimiser's own returned point stops being what is printed. That is the right trade, because the
printed number then cannot contradict the sentence next to it. If the change alters what the
statement says, it comes back to Main before it lands.

## What #574 proved, and what it did not

The guard change was checked on the rebased tree rather than taken from the PR body. Two
behaviours, both run on `239d9a1a`:

- **Dropping `engineering_lessons` stays green.** It is not in the startup metadata (71 tables) and
  it is one of the eleven grandfathers, and with #574's predicate the test passes on a chain
  missing it. On that same chain the old predicate `KNOWN_CHAIN_ONLY_TABLES - extra` comes out as
  `['engineering_lessons']`, so before #574 the guard really did go red on the correct future
  action. A new chain-only table still fails, named: `new in the chain, no model: brand_new_table`.
- **Removing an import still fails with `inline_solve_leases` named.** A real pytest run: with line
  265 of `src/suspensionlab/backend/database/models/__init__.py` removed, the DB-free test failed
  with `inline_solve_leases <- suspensionlab.backend.database.models.inline_solve_lease`.

**What it did not prove:** the chain tests were run with the chain set supplied, not against a real
migrated database. The alembic chain is PostgreSQL-only (`profile_revisions.params` is JSONB) and
there was no server available to build one, so the real chain was never built. The predicate
behaviour above is proved; a real `alembic upgrade head` was not part of it. Whoever takes the
first January window should run the file against a database before merging, which is one command
and costs nothing.

## Things that will otherwise be forgotten

- **`fix/quarter-car-damping-basis` already exists on origin at `78100f02`** - an unrelated stale
  branch, 682 files diverged from master. It was deliberately not touched or overwritten. The
  quarter-car damping work is pushed as `fix/quarter-car-states-the-damping-basis` instead.
  Whoever decides what to do with `78100f02` should do it with the repo in front of them.
- **#788's head `b4193bd1` is not the `1c90eab2` the producing lane named.** It arrived as a
  patch, not a bundle, and `git am` rewrites the committer date. Same tree, same author,
  different committer timestamp. The other three arrived as bundles and carry the exact ids.
- **#786 was merged on `ad47ab62` and its studio build failed**: an import inside a multi-line
  import statement in `app/kinematics/page.tsx`. Repaired in `9eee3d0e`. The defect is written
  up in #792 and guarded in #793.
- **Merging without reading the CI job list is what caused it.** The `Frontend Lint + Unit Tests
  + Build` job was red on that commit and had not been read.

## Known open defects, not yet on a branch

- The `/kinematics` solver chips print `unknown` until `/api/v1/kinematics/info` answers (fixed
  and live as of `ad47ab62`); the underlying placeholder defect is closed, but the cold-load
  flash of `unknown` is a visible change nobody has looked at on a real screen yet.

## Two PRs that are red, and why they are parked rather than fixed

- **#791 `fix/one-assumed-tyre-set`** - CI `report-is-current` fails: the branch's new tests add four
  assertions that are neither grounded nor structural, taking the count to 1716 against a declared
  ceiling of 1712 (`docs/NUMERIC_ASSERTION_GROUNDING.md`). The ceiling was **not** raised: a ceiling
  raised to accommodate the tests that broke it stops meaning anything. The four are behaviour claims
  (a difference band against the old constant gradient, a one-sided threshold on the assumed set's
  stiffness, two semantic-zero checks), not arithmetic identities, so grounding them means computing
  the expected values from the physics - a deliberate job, not a late-night edit. Parked for January
  with the fix being to ground them or to write a reason next to the ceiling.
- **#788 `fix/quarter-car-states-the-damping-basis`** - CI `Frontend Lint + Unit Tests + Build` fails
  on the micro-text guard: `app/quarter-car/page.tsx still contains micro-text class` matching
  `/text-[(8|9|10|11)px]/`. The patch carries UI classes the design guard forbids; the fix is the
  lane's to make, not something to edit past a guard at one in the morning.
