# A page whose tests read it as text is not tested for compiling

**Status:** open defect, found 17 December 2026.
**Found by:** merging #786 into master (`ad47ab62`); the studio build failed 37.6s in.

## What happened

`ad47ab62` added `import { solverChip } from "../../lib/solverProvenance"` to
`frontend/app/kinematics/page.tsx`. The insertion landed *inside* a multi-line
`import { ... } from "../../lib/api_client"` statement, so the file did not parse:

```
35:0  error  Parsing error: Identifier expected
```

Behind the parse error, `tsc` reported two `TS2345`s as well.

Before merging, the full frontend suite had been run and reported
**221 files, 1816 tests passed** - on a file that could not compile. CI's
`Frontend Lint + Unit Tests + Build` job failed on the same commit, and that job
was not read before the merge. Render's studio build for the merge commit exited
1, so the API deployed on the new commit and the frontend did not: master was
ahead of production for about thirteen minutes until the repair (`9eee3d0e`)
landed.

## The defect

Two different things are called a frontend test in this repository:

* **behavioural tests** import the module. Importing it makes the transform and
  the type surface run, so a file that does not parse fails the suite.
* **text-reading tests** open the file with `fs.readFileSync` and assert on its
  contents. They prove things about the *source text* - that a placeholder is
  gone, that a sentence names a path - and they never compile the file.

`frontend/app/kinematics/page.tsx` is covered only by text-reading tests
(`tests/kinematicsInfoNotSilent.test.ts` and its neighbours). So it had no
compile coverage at all, and the suite could report green while the page was
unparseable. The same is true of every page file whose only tests read it as a
string.

This is a hole in the test strategy, not a mistake in one test: the text tests
are doing their job, and the suite's green was true about what they assert and
false about what a reader takes it to mean.

## What the guard should be

Two layers, cheapest first.

1. **Process, available today, no code:** the `Frontend Lint + Unit Tests +
   Build` job runs `next build`, which compiles every page. A merge waits for
   that job's conclusion, not for the suite that ran locally. This is what
   would have stopped `ad47ab62`, and it costs nothing.
2. **Structural, so the unit suite cannot lie again:** every page file that a
   test reads as text must also be imported by some test, so the file has to
   parse and type-check for the suite to pass. Either the text-reading test
   imports the page alongside reading it, or one test walks
   `frontend/app/**/page.tsx` and imports each one. A page with no importer is
   the case to catch, and it can be asserted mechanically:

   ```ts
   // for every page file, at least one test must import it
   const pages = glob("app/**/page.tsx");
   const importers = tests.filter((t) => t.source.includes(`app/${page}`));
   expect(importers.length).toBeGreaterThan(0);
   ```

   A page that needs a browser-only module at import time is a real obstacle;
   that is the one case to record in an allowlist with its reason, the way
   `KNOWN_CHAIN_ONLY_TABLES` works in the schema guard.

## Why it is worth fixing rather than remembering

The next person to touch a page gets the same false green from the same suite,
and the failure it hides is the expensive kind: a merge that deploys one
service and not the other, which leaves production disagreeing with master
while every visible test says the change was fine.
