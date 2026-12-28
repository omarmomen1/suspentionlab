# January 2026 merge queue

**Where this document and a PR body disagree, this document is right.** A body can be corrected in place - since 28 December the queue lane edits them over the API rather than by comment - but a body is still the claim of the lane that wrote it, and this is the record.

**State as of 11:15 EET, 28 December 2026.** Master is `cb7fcab` (the #795 damper-anomaly merge).
The December Render allowance is spent and resets on 1 January; three minutes were left when it was
last checked on 23 December. He gave a standing grant at 05:22 on 20 December - "As long as ur
sure just apply thr fixes" - which covers opening PRs for provable fixes and keeps this queue
ordered; it does not change the merge rule (nothing to master without his word, one at a time)
and it does not change the deploy freeze, which runs to 1 January. The state block below this one,
dated 20 December, is kept as history rather than as the current state.

**Why nothing merges until January:** the December Render pipeline allowance is spent - three
minutes were left on 23 December, and it resets at the start of January. **A merge costs at least one
build whatever it touches**, and two when it touches the frontend. Pushing a branch costs nothing:
GitHub Actions is free on this public repository, and no workflow deploys to Render, which deploys
on commits to master itself.

## Provability and merge order, as of 28 December

Every workflow triggers on `pull_request` only for base branches `main`, `master`, `staging` and
`phase-7-6`, so **a PR based on a feature branch gets no CI at all**. Seven open PRs are in that
position, and each one sits directly on top of a PR that does have CI:

| chain | first (has CI) | then (no CI until the first lands) |
|---|---|---|
| auto-tune | #799 | #800, then #805 |
| macpherson | #808 | #811 |
| kinematics | #810 | #814 |
| tyre / steer | #791, rebased at `6d75625c` | #796, #838 |
| unsprung | #836 | #837 |

**The rule:** when a parent lands, the child is rebased onto master in the same pass and its CI read
before anything merges on top of it. A child that merges while its base is still a feature branch is
the failure this order exists to prevent. No trigger change is proposed: the parents are the gates,
and CI minutes are the thing that cannot be spent freely.

**Timing work, and one ordering constraint that is not obvious.** #839 replaces the cockpit test's
0.5 s wall clock with pool-thread and in-flight assertions; #840 converts four more timing
assertions and adds coverage for the saturated-pool path. **#839 has to land before #835**: #835's
shard 3 fails on the old cockpit assertion, twice, at 0.746 s and 0.782 s, and it cannot go green
until that assertion is gone. The failure was neither a flake nor a broken pool - `bounded_run` has
no inline fallback and the solve never runs on the event loop; the number is a cheap request's own
latency under GIL contention.

**Where the queue stands today.** Green and waiting: #831, #833, #834, #836 (apart from the
quarantined legacy Playwright suite), #840 and #839 once their shards finish, plus the older
#827, #823, #822, #821. Green apart from the inherited `Measured data: 23 known (13 unclassified),
3 new` scheduled job: #832. Blocked on #839: #835. Closed as superseded: #825, whose change is
carried by #828. Held at `978b3cc1` by his instruction: #727.

**What each service actually watches, established 20 December after being got wrong.** The
Blueprint's own header says "The API is not in this file", and the API block at the bottom of
`render.yaml` is commented out - so the repository does not describe the API's deployment at all.

- **Studio** (`suspensionlab-studio`, defined in `render.yaml`): `buildFilter` watches
  `frontend/**` and `render.yaml` only. A backend-only or docs-only commit does not rebuild it.
  Confirmed by observation: it still serves `b56a7eda` after merges that did not touch `frontend/`.
- **API** (`suspensionlab-api-docker`, configured outside this repo): **watches everything.** The
  #812 merge touched only `telemetry-check/` and the API rebuilt anyway - `/ready` reported
  `cc19611` with `build_time 2026-12-20T03:24:55Z`, one minute after the commit.

The wrong version of this costed #812 as free, on the reasoning that the one `buildFilter` in the
file covered both services. It covers the one service the file defines. Any future claim of the
form "this is safe because nothing watches it" has to name the service and where its configuration
lives, or it is a guess about a file that does not mention the service at all.

## State as of 23 December: the freeze is lifted for code, and the merge word is per-PR no longer

**Two of his decisions, both on 23 December, both in his own words.** At 01:48 he lifted the freeze
for code work - "lift it" - so branches carry real changes again. At 01:49 he lifted the per-PR
merge word: **"merge green PRs yourself, one at a time, and stop if one goes red."** The limits
around it are unchanged and still his: inside the 8 rules and the app scope, and **anything that
moves a recorded physics hash is not merged on this lane's judgement** - it goes back to him as a
detailed pack for Neon, who owns the pin.

**The Render allowance is the constraint that did not move.** Meter **493 of 500** minutes for
December. The API service watches everything, so **every merge to master spends at least one build
there**, and the allowance resets on 1 January rather than growing. Merging is now permitted and
still costs minutes; that trade is his to make per merge, and this lane reports what each one spent.

**Nothing is being bumped for the pillow advisory, and the gate is what changed.** `pip-audit`
fails on any advisory at any severity, and the step that calls it is named "Block on
CRITICAL/HIGH vulnerabilities in the pinned set" - the filter was in the name and never in the
code. GHSA-rr9w-vmjp-9cg9 / CVE-2026-137940 on `pillow 13.0.0` is **MODERATE** and lists **no
patched version**, with 13.0.0 the newest release, so there was nothing to bump to. `pip-audit` has
no severity flag - unlike the Bandit step beside it - so the classifier looks each severity up from
OSV, fails only on CRITICAL and HIGH, **fails closed when a severity cannot be established**, and
fails on an expired or unmatched acceptance. The one acceptance is scoped to a **path**: pillow
arrives via reportlab, which four modules import to build PDFs, and nothing imports `PIL` or
`ImageMath` or opens a TIFF. "We do not use pillow" would have been false, and more false the day
someone draws an image in a PDF. Reported-not-blocking is only honest if it is visible, so the
report goes to the job summary and a second step raises an issue for anything reported and not
accepted.

### Four branches landed as PRs on 23 December, from bundles carried by other lanes

Each arrived as a git bundle plus a patch from another agent's workspace, and each was verified rather than taken on description: `git bundle verify`, the bundle's tree against the patch applied to a clean checkout of `cb7fcab6`, and the diff read for what it actually touches. A bundle whose only ref is a branch does not answer to `HEAD`; it needs `git fetch <bundle> refs/heads/<branch>:refs/heads/<branch>`.

- **#818 `feat/twin-lap-engine`** - **`86a79222`**, two commits. Adds `src/suspensionlab/physics/twin.py` (1149 lines, new), the `/api/v1/twin/analyse` and `/parameters` routes under `solver_gate`, the `/twin` page, and a self-generated bench pair labelled as a machinery check. **It adds a physics file and moves no recorded hash**: `pre_phase4_3_hashes.json` is untouched. Local: 34 passed across the twin tests, the solver-route guard and the three protected-physics guards. **It is three over the ceiling** - the counter reads 1715 against 1712, so `report-is-current` will be red and it is the branch's own red.
- **#819 `premium/tokenize-lime`** - **`8cd9ae99`**, one commit, 35 files, all under `frontend/`. The second lime `#d6f56e` collapses into `hover:brightness-110`, so the signal token is the only lime: the hex appeared in 35 files on master and in **zero** on the branch. Class strings only, checked line by line. The swap is not pixel-identical by construction - a filter rather than a painted colour - and nobody has looked at it on a screen.
- **#820 `premium/navbar-flat`** - **`0f5a6b92`**, one line in `Navbar.tsx`: the glass bar becomes `bg-carbon border-b border-hairline`. Both tokens exist in `frontend/app/globals.css`, and both are used widely on master, so neither is a class that silently does nothing. What moves is opacity (95% to fully opaque) and the loss of the blur; the border colour is unchanged at 0.08 alpha.
- **#821 `premium/polish`** - **`a3c854aa`**, three files, five lines. **Not mergeable as it stands, and not merged.** `billing: "/ mo"` on the Pro card renders "$79 / mo" beside the price, which is the claim `frontend/tests/pricingHasNoMonthlyClaim.test.ts` exists to prevent (added `5f856050`, 15 December, because nothing in the Gumroad routes enforces an expiry). The guard asserts three literals and `"/ mo"` matches none of them, so it stays green while the claim returns. The landing copy change also turns `frontend/tests/uiV2Phase1.test.ts` red, which asserts the page still contains "401 auth_required" - measured at this head, 1 failed and 30 passed. Main's ruling: the pricing line is reverted on the branch and a corrected bundle is coming; **do not merge #821 until it arrives**.

### #821 round eleven, and the two things a mechanical diff hides

`b726ea8e` (eleven commits). Verified the same way - bundle against patch by tree, `f4ac2882` both
sides - and two findings came out of it that a skim would have passed.

**The current-plan border does not distinguish the most common case.** The card takes
`border-signal` when it is the current plan, but the Pro card's own `color` is already
`border-signal`, so for a Pro subscriber the outline is identical to what the card always has and
only the white pill and the neutral CTA mark it. It distinguishes for Starter and Team, whose
cards are `border-line`.

**The token pass is a rename with one semantic consequence.** Every `prefix-[#hex]` literal that
disappeared was checked against the token that replaced it: 189 of 212 line pairs are an exact
same-value rename, and the remaining 23 are lines that gained colour in the pricing restyle rather
than renamed anything. The consequence is `--color-emerald-300` and `--color-green-300` both
becoming `#C8F04B`: **every success state anywhere in the app that uses `emerald-300` or
`green-300` is now the accent lime.** That is a semantic change in a refactor's clothing, and both
are being fixed rather than merged.

### #821 stops at eighteen commits, to be reviewed whole after the reset

`3df71c7e`, eighteen commits. Main's ruling on 23 December: **it stops here and is reviewed as a
whole after the reset** - it was growing through the night, and a branch that keeps absorbing
changes is not reviewable commit by commit. **Do not merge it before 1 January whatever else
happens.**

Two things from the last two rounds that belong in the record rather than in a chat log.

**The handling assumption notice went neutral, and the rule it cites is not his words.**
`3df71c7e` moves that notice off the lime accent: hairline border, grey icon, white heading, chips
on a faint white wash, with both testids and `role="status"` intact and the copy untouched. The
commit says "Omar's rule, in his own words from the Nov 27 audit". The rule is real
(`knowledge/preferences/design/suspensionlab-visual-design.md`) but its provenance is
**"Instinct's pick, he said 'go with ur pick' (Dec 2 ~11:03am)"** - it was our proposal that he
accepted. The Nov 27 quote was about orange and lemon on one page. The change stays; the message
is being rewritten. A commit that puts our suggestion in his mouth is how a later reader ends up
defending something he never asked for.

**And one recorded preference points the other way.** The same file records that he called white
text on a solid lime box "very eye hurting" and approved "dark card + lime border + light text" -
so a lime border on a dark card is a treatment he has liked on a notice. This commit removes it
from this one. Both can be right - one was about contrast, this one about reserving the accent for
controls - but if he asks why the lime border went, the honest answer is the neutral-warnings rule
he accepted on 2 December, not "his own words".

### Merge order after the reset, and two branches that will collide

**Order: #819, then #821. #820 is independent of both.** #819 is one mechanical substitution across
35 files and resolves clean; #821 is the bigger diff and should absorb the conflicts on the later
base rather than the other way round. The two are not independent: **eleven files are in both
diffs**, and in several of them the same className strings are edited - the `hover:bg-[#d6f56e]`
line #819 replaces with `hover:brightness-110` is the same line #821's token pass walks past.
`auth/login`, `auth/register`, `evaluation` and `pricing` are the worst of the eleven. This is a
sequencing fact, not a defect in either branch, and it should be settled before the reset rather
than discovered on the day.

**The green restore is coming out of #821.** The restore itself works - emerald and green return to
a ramp anchored on `#4AD991` - but its provenance was wrong in the brief. The lime-on-green change
did **not** arrive with #795; it is `29034057`, "fix(ui): purple/blue/teal scales neutral, green
scales lime; chart palette has no green or amber", dated **2 December**, and the values are
identical on master `cb7fcab` and on `ad4f51e2` before #795. So restoring green reverses a
deliberate decision made by another lane, whose commit message states the intent. It is being
pulled out of #821 and put to that lane as a question rather than merged over the top of them.

### 23 December, 07:20: the meter decides it - nothing merges before 1 January

**Three build minutes left on the December allowance, and it resets on 1 January.** Main's ruling
on that figure: **nothing merges until the reset unless he says otherwise.** That settles the
question the earlier sections left open. The queue is parked, not stalled: every item is verified
as far as verification goes without a deploy, and each one waits for the month.

**#821 `premium/polish` is parked with one change owed.** The corrected bundle (`ed6501c3`, three
commits) reverted the Pro cadence and moved the landing-copy guard test. The reverted line was the
important part: `billing: "/ mo"` had put "$79 / mo" beside the price, which is the claim
`frontend/tests/pricingHasNoMonthlyClaim.test.ts` exists to prevent. The remaining objection is
narrower - the moved guard now also asserts `not.toContain("401 auth_required")`, and the status
code it forbids is still the truth (`security/auth.py:601` still raises it). Dropping a true
statement from the copy is a legitimate choice about jargon; forbidding the string in a test locks
the vaguer wording in and would fail a future edit that restored an accurate, specific message.
Main has asked for that clause to come out before it merges.

### Merge order as of 23 December (this supersedes the order below, which is kept as written)

1. **#817** `ci/severity-gate-and-accepted-advisories` - **`22a5d7d7`** - the gate fix above, on his
   explicit sequencing: it lands before #815, because #815 is red only through this gate. Its
   Security workflow is green at `22a5d7d7`, including the step that used to fail and the new
   issue-raising step.
2. **#815** `fix/anonymous-limits-per-account` - **`86215187`** - blocked until #817 lands, then it
   re-runs and is judged on its own checks.
3. **#813** `fix/trust-badge-truncate` - **`af1aa7e7`** - six tests, fail-before proved.
4. **#814** `fix/solver-claims-scope-the-corner` - **`c030552d`** - stacked on #810's branch, so it
   cannot merge before #810.
5. Then the 20 December order below, from #795, with one exception: **#812 is merged** -
   `cc196118` on master, verified rather than taken from the click, and the live telemetry page is
   no longer ahead of master.

**#816** `analytics/admin-traffic-page` - **`a430dcb1`** - is open and is not this lane's; recorded
here so that a later reader does not find it unaccounted for.

## Priority change, 20 December: #812 goes first

**#812 `telemetry-check-paid-path`** - **`397cb8baaa1745aa689123f953d8ca3f7c6a9ce6`** - outranks everything, including #795. The live page at https://suspensionlab-telemetry.pages.dev already runs three commits master does not have, because it was deployed from a branch: the phone stats layout fix, the paid written-read line, and the `.ibt` refusal that offers a way forward. **A future deploy from master would silently revert all three**, and the paid path pointing at the live gig would disappear with them. It is the only item here whose absence actively undoes work that is already serving.

Three commits, three files, all under `telemetry-check/` - `app.js` +19/-4, `index.html` +14/-1, `styles.css` +40/-3 - and no Render build, because the buildFilter watches only `frontend/**` and `render.yaml`. It supersedes branch `live-telemetry` at `9bb0db66`, which carries only the first of the three; that branch should be closed rather than left as a second path.

## Then #795, the damper anomaly

**#795 `fix/damper-anomaly-unit-ranking-and-bound`** (`cdac4839`) is second, and first among the buyer-visible defects. /digital-twin was publishing a physical impossibility - five damper impacts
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

   **Superseded clause, recorded rather than edited away:** #800's body says the numeric assertion ceiling is
   "unchanged at 1712 of 1712". That was true at its own commit `d9f5348c`, and it was superseded by #804's
   gate, which corrected the same counter to 1711 when the file list began coming from `git ls-files`. A stale
   clause, not a wrong number: it is recorded here with both figures rather than recreated as a new PR.

   **#800 at `d9f5348c` is green on that job**: 1712 against 1712 by running the counter, 21 tests
   across the six autotune suites, the quarter-car frontend test 9 of 9. Its body was issued once, on
   this head, after three rounds of checking claims against the code: the parse-worker request, a
   2227 that the code reports as 727, and a sentence promising the damper fields on every status
   including failed, which a failed run does not return. It cannot merge before #799 does.

   **#805** `fix/autotune-metrics-v2` - `6e05dff0` - is the third of the stack, based on #800's
   branch. The panel printed a damper and a damping ratio that describe different dampers: on the
   app's own default preset it printed 727.0 Ns/m while reporting zeta 0.25, the ratio at the
   optimiser's 1610.9; the zeta of the damper it printed is 0.1128. The numbers now come from the
   printed damper, and RMS moves with them, 0.401307 to 0.331301. Measured on the real preset, not
   on a stub, which is the only reason the sign of the error was caught: the stubs put the factor
   at 2.18 with zeta too low, the real preset gives 2.22 with zeta too high.

   #799 is 80 commits behind master and gets rebased when the window opens, not before.

3. **#804** `fix/numeric-assertion-delta-gate` - `0d88f453` (head moved from `98df4c04`), opened 17 December. A CI gate
   change, not a claim: the ceiling becomes a delta against the merge base with three clauses,
   so a PR is judged on what it adds rather than on the whole tree against a fixed wall. It
   sits near the front because it governs how everything behind it is judged, and behind
   #795 and #799/#800 because those are buyer-visible defects. The gate was probed rather
   than trusted: one committed ungrounded assertion makes it exit 1 and name the file.

   **Certified by CI, at `0d88f453`.** The counter was not reproducible locally: three fresh
   checkouts of one commit gave 1711, 1712 and 1717, which was an inconsistency rather than a
   range. The cause was the scan walking the filesystem, so any untracked `.py` under `tests/` was
   counted, and the scanner resolving its root from its own location rather than the working
   directory. The file list now comes from `git ls-files`, the report prints which tree it scanned,
   and a regression test drops an untracked probe in and asserts it is not listed. `report-is-current`
   on `0d88f453` is green with the declared ceiling at 1711, which means CI measured the head at
   1711: the drift was real and the 1712 was one stale.

4. **#802** `fix/tire-provenance-label` - `50a0faa8`, opened 17 December. The tyre model's
   provenance record claimed a published Pacejka set that the coefficients are not: nominal
   load 4000 N against the published 4850, pCy1 1.30 against 1.3507, pDy2 -0.10 against
   -0.18033, with the origin recorded nowhere. Both defaults now say the origin is not
   recorded. Placed high because of reach: an exported report that names a false source leaves the
   building with his name on it and is read by someone else without him in the room, while a
   disclosure sentence on a page is seen by whoever visits. Same defect class as the lap-sim
   disclosure, different reach, and reach decides the order.

   **It is red, and the red is its own.** CI on `50a0faa8`: three guards fail because the change
   edits two of the 82 protected physics files, `magic_formula.py` and `tire_model.py`, without
   re-pinning them - `test_phase7_1_solver_interop_contract.py::test_30_all_81_protected_physics_files_remain_unchanged`,
   `test_phase4_3_historical_backfill.py::test_28_production_physics_unchanged` and
   `test_hygiene_wave66_followups.py::test_frozen_physics_hashes_are_clean_and_complete`. The fix is
   the re-pin the auditor did on #798, with the previous hashes recorded. `report-is-current` is
   also red at **1714 against 1712**, two over, from the two new guards' assertions, so this one
   needs grounding or a reason next to the ceiling as well. `Measured data` went from 3 new to 10.

   **#806** `fix/fsae-vertical-rate-measured` - `e7bd4c41`, opened 17 December - belongs with the
   same tyre work. The FSAE set's VERTICAL_STIFFNESS moves from an assumed 130,000 N/m to a measured
   100,173, derived in the guard from the published 100.173 N/mm so the number and its citation
   cannot drift apart; the set stays `ASSUMED_DEFAULT` with that one coefficient recorded in
   `measured_coefficients`; the base set's two grip numbers now say their origin is not recorded;
   and `docs/calibration_retirement_s_tire_116.md` retires an s_tire of 1.16 that was fitted on a
   20.0 base and applied to a 15.0 one, 23.2 against 17.4. It also labels the lap-sim grip level
   1.38 as a calibration rather than a measurement, reading the figure from the constant, and fixes
   two grip-scale bugs where a multiplier was applied as an absolute - a neutral sweep ran mu 1.0
   against a 1.05 and 1.10 baseline, and a grip factor of exactly 1.0 took a different branch from
   1.001. Three of those four guards fail on the code before the change. The label's placement is
   guarded but not visually verified: the page needs the backend and an authenticated session.

   At `4cc32d7d` it re-pins **three** protected physics files, not two: `magic_formula.py`,
   `setup_sweep.py` and `optimization_engine.py`, with the previous hashes under
   `tire_grip_provenance_previous_hashes` and a single-purpose note. The three protected-file guards
   that were red now pass in this lane: `test_phase7_1::test_30_all_81_protected_physics_files_remain_unchanged`,
   `test_phase4_3_historical_backfill::test_28_production_physics_unchanged` and
   `test_hygiene_wave66_followups::test_frozen_physics_hashes_are_clean_and_complete`.

   **#802 and #806 edit the same protected files**, `magic_formula.py` above all, so whichever lands
   second re-pins on top of the first. The manifest is the auditor's, so the second re-pin goes back
   to the auditor rather than being done in this lane.

   **Still red, and why.** `test_phase7_1::test_20_malformed_structured_files_fail_safely` fails on
   clean `b56a7eda` as well as here, so it is inherited rather than this branch's;
   `test_phase7_1::test_32_alembic_topology_remains_valid` passes on both. `report-is-current` is
   red at 1714 against 1712, and that is left alone deliberately: the assertions are being grounded
   on #802's branch as a fixture with a published source, so #806 may stay red until that lands and
   this branch picks it up.

   **Open question for January, not acted on today.** `apexsim/tire_model.py` is not in the
   protected physics map, yet it carries the FSAE vertical stiffness, which is a physics coefficient
   that changes how the tyre behaves. A coefficient that matters can move in a file the pin does not
   cover, so the map is incomplete for this class of change. Whoever owns the pin should decide
   whether that file belongs in it.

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

## Opened after this document was written (17 December, afternoon)

- **#807** `fix/trial-budget-on-monte-carlo-active-durability` - **`beface5fab5bc1dd3f2443af2111e2434bac5145`**, two commits (`91e3401c`, `beface5f`), not to be squashed. Billing, so it sits with the trial work rather than in the visible-defect order above. Three solver routes did not spend the trial evaluation budget they are sold on and monte-carlo charged nothing for anybody. The baseline it turns green is measured, not quoted: on master **`b56a7eda9164dbe64e5ae0596db346187953cb5a`** the file is **11 failed, 8 passed of 19**, identical in two clean checkouts, and on `beface5f` it is **19 passed**. Quarter-car passes on master, so #759's fix holds.
- **#808** `fix/macpherson-strut-parity` - **`c14aafe3de75f2d1f8cb7b18b09ba83adf646527`**, four commits off `b56a7eda`: the Python reference had no strut model and fabricated a short upper wishbone, the native roll centre was built off the kingpin instead of the strut axis, the bump profile ignored its frequency field, and the fourth commit untracks the stale `kinematics_core.cpython-310-x86_64-linux-gnu.so` that made the new parity guard red locally. The main auditor accepted all three physics commits and set three conditions on the body, all of which it carries: the 0.35 s to 0.25 s bump default stated plainly, the fact that nothing pins the old 0.30-0.65 window, and which CI job builds the extension the guard needs (`ci.yml:164`, pytest at `ci.yml:213`, same job).
- **#809** `fix/manifest-integrity-asserts-the-certificate` - **`bc0c31b8c68bac6f1c560c9642dc2741c5b03de0`**, one commit. `test_phase3d_manifest_integrity` asserted a live count of 53 on a frozen certificate; it now asserts the certificate is intact instead. The file skips without the licensed dataset, so CI's dataset job is its first real run.

**A note on numbers in this document and in PR bodies.** Two bodies opened this week carried pass/fail counts that did not reproduce when re-run against the sha they claimed: #802's "106 across sixteen tire suites" is 129 across eighteen, and #807's "140 regression green" is 169 passed and 5 skipped across fourteen. Both are corrected in comments on the PRs, because the tooling here has no action that edits a PR body. Every count in this document now names the sha it was measured on; a count without one is not evidence.

## #358, the Evidence Graph Postgres guard: both halves proved, proof on #663

**#358** `eb4d3236` - four commits, not two: `72c1e5e3` runs the four Evidence Graph suites on Postgres instead of SQLite, `eb4d3236` fails CI when they skip for want of Postgres, and the proof lives on `proof/358-revert-on-postgres` (#663) as `5e3ea0fb` and `4f338beb`.

**The guard is proved on both conditions.** The skip condition was already exercised: with `DATABASE_URL` unset the four modules gave 21 passed and 86 skipped, 82 carrying "requires PostgreSQL", and `scripts/ci/check_postgres_suites_ran.py` named every one and exited 1. The absent-module condition had never been run and now has: the script driven directly on three synthetic junit files gives **exit 0** when all four modules ran and none skipped, **exit 1** naming each case and module when all four skipped, and **exit 1** naming `tests/test_phase4_3_historical_backfill.py` when one module is absent. The limit: that is the script driven directly, so it proves the logic and not that the workflow wires its exit code into the job.

**The suite is proved to catch the bug it exists for.** Head `4f338beb077ba83fa2493b0928e59a63f003fd90`, run https://github.com/omarmomen1/suspentionlab/actions/runs/48959773641, five days ago, with the #354 fix reverted against real Postgres:

- shard 2 of 4 - failed, "1138 passed, 166 skipped, 1 xfailed, 30 errors in 646.37s", errors in `tests/test_phase4_2_evidence_graph_traversal.py`
- shard 3 of 4 - failed, "25 failed, 1022 passed, 164 skipped"
- shard 4 of 4 - failed, "1062 passed, 176 skipped, 7 errors", 5 in `tests/test_phase4_4_ui_e2e_integration.py`
- shard 1 - passed; aggregate: "the shard matrix finished 'failure', so the suite is not green"
- error, identical everywhere: `sqlalchemy.exc.ProgrammingError: operator does not exist: integer = character varying`, on `investigation_code = $1::VARCHAR OR investigation_number = $2::VARCHAR` with `('INV-101', 'INV-101')`

So #358 goes into the queue on its own merit. **#663 must not be closed until #358 lands** - it is the only thing carrying the proof.

**A lesson recorded because it cost a wrong answer:** the proof was looked for in the commits and not in the Actions tab. "Neither commit carries a result" was true of the commits and false of the PR. The run record existed, dated, with the result in it. A proof not recorded where you looked is not a proof not recorded.

**Unread red, noted rather than chased:** the Measured data workflow also failed on `4f338beb`, 29m 46s. It is on a branch that deliberately reverts the #354 fix, so it is plausibly a consequence rather than a separate finding - but nobody has opened the log, so it is a known unknown, not a clean result.

## #637, the pre-solve handling label: rebased and ready, one check owed

**#637** `handling-label-before-solve` - **`4c1300ae7cb2f111de863bbe32a40842c31287f7`**, a merge of `origin/master` into `74663789` (the 11 December commit, off `922adad4`), pushed as a fast-forward. Clean merge, no conflicts, no reformatting. `origin/master` is merged in rather than cherry-picked, which is this repo's practice, and both files the PR touches had moved on master since it branched - `handlingBalance.ts` and `app/handling/page.tsx`, five commits including the car-naming strip and the Reset confirmation.

Before the first solve the /handling hero read "Understeer at 1 G, RC from your K&C table" over a dash with every tile Not run - naming a data source when no solve had returned a notice and the workspace might have no table at all. `kusAtLimitHeroLabel` now takes whether a solve has returned a diagram; before it has, the label says the heights are not known yet and names no source, because the 1 G number is never quoted bare in that file - it swings about threefold across plausible roll-centre pairs, so a bare "Understeer at 1 G" would read as a property of the car. After a solve it is exactly `kusAtLimitLabel`, so both existing labels are unchanged.

Verified on the merged tree: `frontend/tests/handlingBalance.test.ts` **17 tests, 17 passed**, call site intact at `app/handling/page.tsx:790`. **Owed: nobody has looked at the pre-solve rail on a screen, and it has never run against a deployed build.** Recorded on the PR as well, because the body cannot be edited from this lane's tooling.

## January items from the solver-claim audit

Found while sweeping all 39 signed-in pages for solver, backend, implementation, C++, python, newton, native, scipy, kernel and transliteration. #810 fixes the copy; these three are not copy fixes and are recorded rather than acted on.

- **/kinematics offers five geometry presets and none of them is a strut**, while the model status panel says Topology DOUBLE WISHBONE. A strut customer cannot select their own corner anywhere, so the one claim that is true of them is the one they cannot reproduce. A feature gap, not a false claim: struts are not exposed today, so the page is consistent now and stops being consistent the moment they are. It belongs with the strut exposure work.
- **/report carries `SOLVER_LINEAGE` and `PHYSICS_VERSION` but no field that could carry a corner type** if a kinematics run ever produced a report. Latent, and it belongs with the same work rather than with a copy fix.
- **Anti-dive and anti-squat may be structurally zero on the default corner.** Probing `compute_anti_geometry_point(DEFAULT_HARDPOINTS, axle, dz)` on `b56a7eda` and on `92ea6411` returns **0.0 for anti-dive and anti-squat on both axles at 0, +25 and -25 mm of travel, on both trees**. If the default hardpoints put the side-view instant centre at infinity, the field is a structural constant rather than a measurement, and any page displaying anti-dive is displaying a number that cannot be anything but zero on the default. A question for the page side, not a fix: whether anti-dive is displayed at all, and if it is, whether it says the corner it is evaluated on has a parallel side-view axis so the zero is a property of the geometry rather than of the setup. Not chased on #808; recorded here.
- **/docs FAQ says "The RK45 ODE engine returns results in under 1 second".** Nobody has measured that on the Render host. It is an unverified performance claim, recorded here rather than reworded, because the honest fix is a measurement and the measurement is a January job.

Direction of travel worth recording: the audit found **nothing** saying "two backends", "both implementations", "cross-check" or "identical results". The old "Results identical, computation slower" line is gone from the app. What is left is vagueness about which solver and which corner, which #810 fixes, not claims of agreement.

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
