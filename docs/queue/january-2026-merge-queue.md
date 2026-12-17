# January 2026 merge queue

**State as of 09:18 EET, 17 December 2026.** Master is `b56a7eda` (#793 merged this morning); both
services are deployed on it (studio `built_at 2026-12-17T07:16:41Z`, API `build_time 07:16:24Z`).
Meter **491 of 500**, 9 minutes left.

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
   publishing a physical impossibility.
2. **#791** `fix/one-assumed-tyre-set` - `3e60a47`, then **#796** `fix/steer-compliance-term` -
   `60534f12`. They are stacked: #796's base branch IS #791's branch, so #796 cannot merge first.
   #791 is currently red on the numeric ceiling and needs its four assertions grounded before either
   can land.
3. **#784** `fix/claims-row-names-the-measured-data` - `5ca85c54`
4. **#785** `fix/golf-replay-prints-its-configuration` - `7c550c1f`
5. **#574** `drift-guard/allow-dead-table-removal` - `94e49984`
6. **#789** `fix/handling-yaw-reading-provenance` - `213cd985`
7. **#790** `validation/giulia-reference-dataset` - `dc21233f`
8. **#792** `docs/text-reading-tests-cannot-see-a-parse-error` - `fd4e91a2`
9. **#794** `docs/january-merge-queue` - this document
10. **#793** `guard/every-page-file-must-parse` - **MERGED** `b56a7eda` on 17 Dec, both services
    verified on it.

Anything based on `4f2fc552` needs a rebase onto whatever master is by then; the merge commits to
avoid are `ad47ab62` (broken frontend build, repaired in `9eee3d0e`) and anything older than
`9eee3d0e`. Master is `b56a7eda`.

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
