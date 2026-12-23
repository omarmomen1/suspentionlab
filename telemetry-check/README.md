# Telemetry Check

A free, no-sign-up page: drop one telemetry file, get the measured friction envelope,
the speed trace, and a plain readout of what the file actually contains.

Built to the 12-page specification delivered 13 Dec 2026
(`/downloads/Telemetry-Check-Specification-c9fdad29.pdf`), which is not in this
repository; the decisions it settled are restated here so this directory stands on its own.

**Nothing is deployed.** No Cloudflare project exists, no domain points here, and the
live app and its hosting are untouched. This directory is a static site that a host
could serve as-is.

## What it reads, and what that has actually been tested on

| Format | How it is read | Tested on |
| --- | --- | --- |
| Generic CSV (any exporter) | header row found by scanning for cells that name channels we know, so a metadata preamble is fine | constructed fixtures in `fixtures/` |
| MoTeC i2 CSV export | same CSV path, with the metadata preamble and the units row | a public MoTeC-format CSV export (2 data rows, `allefrv1/Open-Motorsport-Engineer`, `fixtures/public/trace/motec-canonical.csv`) |
| AiM Race Studio 3 CSV | same CSV path, including `;` delimiter and decimal comma | constructed fixtures only. No real AiM export has been tested |
| Racelogic `.vbo` | its own parser, to the published structure (`developers.racelogic.co.uk/Portal/Tutorials/tutorialVBOfilestructure.html`) | a real Video VBOX log, 49.9 KB, 113 samples at 10 Hz (`haruiz/apexai`, `telemetry-data/VBOX_files/VBOX0133.vbo`) |
| MoTeC `.ld`/`.ldx`, AiM `.xrk`/`.xrz`/`.drk`, iRacing `.ibt`, `.mat`, archives | refused, with the export path named | the refusal path is tested |

The real files above were used to validate the parsers locally. They are **not** committed:
they are third-party data, and this repository is public. The committed fixtures are
constructed, and they are test data, not a demo lap. The page ships no demo lap at all.

**In one sentence: the `.vbo` parser was run against one real Video VBOX log
(`haruiz/apexai`, `telemetry-data/VBOX_files/VBOX0133.vbo`, 51,133 bytes, 113 samples at
10 Hz) and the CSV path against one public two-row MoTeC export; both are third-party
files, so neither is in this repository, which means the committed tests run on the
constructed fixtures in `fixtures/` and a green suite proves the parsers against those
fixtures only; AiM's export is proved on the format alone; the binary formats are refused
by design.**

## What it does not do

- No setup analysis, no advice.
- No simulation, no comparison against a model.
- No lap times, no per-lap comparison. One file is one continuous record.
- No derived channels. No `vert_g` from damper travel, no `rh_fl` from `damper_fl`.
  Those exist in `frontend/lib/telemetryCsv.ts` for the studio's correlation work and
  are deliberately not reused here.
- No zero fill. A missing sample stays `NaN` and shows up as coverage, because a zero
  that was not measured reads as a measurement.
- No report from a `.vbo`. The written report is produced from a CSV export. The `.vbo`
  reader exists so the file can be inspected here, not so it can be ordered as-is; a
  VBOX owner exports the log to CSV for the report.
- No email capture, no analytics, no cookies, no third-party request of any kind.

## Where the numbers come from

`lib/channelContract.js` is generated from `frontend/lib/channelContract.json`, itself
generated from `src/suspensionlab/physics/telemetry_dataset.py`. Run
`node scripts/sync-contract.mjs` after regenerating the contract; a test fails if the
module and the generated JSON disagree.

It is a JS module and not a JSON file on purpose. A JSON file would be fetched by the
worker after the page had loaded, and the page says it makes no network request after
load. A static import is part of the page, so that sentence is true and visible in a
network panel. A test fails if `fetch`, `XMLHttpRequest`, `sendBeacon`, `new WebSocket`
or a dynamic `import()` ever appears in the page's scripts.

Matching is **exact** on the normalised header. There is no substring matching: that is
how `damper_fl_temp` becomes a damper position. `lib/channels.js` carries two small
tables of additions the contract does not have (a handful of real spellings such as
`steerangle`, and `m/s2` for the acceleration channels), each one exact and documented.

Units come from the file: a bracketed header unit or a units row. When a file states no
unit, the column is read in the channel's canonical unit and the inventory says
"(assumed)". An unknown unit is refused rather than assumed.

## Run it

```bash
cd telemetry-check
node --test 'tests/*.test.mjs'     # 22 tests, no dependencies
python3 -m http.server 8099 --directory .   # then open http://127.0.0.1:8099/
```

No build step. No npm install. The page is plain ES modules and a module worker.

## Files

- `index.html`, `styles.css`, `app.js` — the page, using the studio's tokens from
  `frontend/app/globals.css`. No webfont request: a font fetch would tell a third party
  who visited.
- `parse-worker.js` — reads the file off the main thread.
- `lib/channelContract.js` — generated channel vocabulary, imported statically.
- `lib/decode.js` — encoding detection (UTF-8, UTF-16LE from Excel, cp1252), refusals, caps.
- `lib/csv.js` — delimiter, header-after-preamble, units row, decimal comma, missing values.
- `lib/vbo.js` — `.vbo` sections, standard channels, `hhmmss` time with midnight rollover.
- `lib/compute.js` — session facts, channel states, friction envelope, speed trace.
- `tests/` — `node --test`, fixtures included.

## Caps

50 MB per file, 512 columns, 1,000,000 rows, 20 s parse budget. A file over any of them is
refused with what to do about it. The 50 MB ceiling matches the paid API's own limit, so
this page never promises more than the product takes.

## Deploying (not done, and not to be done without his word)

Cloudflare Pages, no build command, output directory `telemetry-check`. That is a
publish action on his account and needs his approval first.
