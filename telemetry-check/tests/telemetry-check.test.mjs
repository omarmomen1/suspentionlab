import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

import { parseTelemetryFile } from '../lib/parse.js';
import { parseCsv } from '../lib/csv.js';
import { buildIndex, matchHeader } from '../lib/channels.js';
import { decodeBytes } from '../lib/decode.js';
import { CONTRACT } from '../lib/channelContract.js';

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, '..');
const contract = CONTRACT;
const index = buildIndex(contract);
const fixture = (name) => readFileSync(join(root, 'fixtures', name));

function parse(name) {
  return parseTelemetryFile(fixture(name), name, contract);
}

function keys(result) {
  return result.channels.map((c) => c.key);
}

test('generic CSV: session facts come from the file', () => {
  const r = parse('generic-synthetic.csv');
  assert.equal(r.meta.format, 'csv');
  assert.equal(r.session.samples, 600);
  assert.equal(r.session.rateHz, 20);
  assert.equal(r.session.durationSec, 29.95);
  assert.equal(r.session.timeQuality, 'monotonic');
  assert.ok(keys(r).includes('speed'));
  assert.ok(keys(r).includes('lat_g'));
  assert.ok(keys(r).includes('long_g'));
});

test('a gap stays a gap: missing samples are never filled or zeroed', () => {
  const parsed = parseCsv(decodeBytes(fixture('generic-synthetic.csv')).text, {
    index,
    maxColumns: 512,
    maxRows: 1_000_000,
  });
  const lat = parsed.columns.find((c) => c.key === 'lat_g');
  assert.equal(Number.isNaN(lat.values[105]), true, 'sample 105 is blank in the file and must read NaN');
  assert.equal(lat.finiteCount, 588);
  const r = parse('generic-synthetic.csv');
  const latRow = r.channels.find((c) => c.key === 'lat_g');
  assert.equal(latRow.coverage, 98);
  assert.equal(latRow.state, 'VALID', 'a 2% gap is reported in the coverage, not flagged as gappy');

  // Above 5% missing the state changes, and the missing samples are still missing.
  const lines = ['Time (s),Lat Accel (g),Speed (km/h)'];
  for (let i = 0; i < 40; i += 1) lines.push(`${i * 0.05},${i % 5 === 0 ? '' : '1.0'},100`);
  const gappy = parseCsv(lines.join('\n'), { index, maxColumns: 512, maxRows: 1000 });
  const col = gappy.columns.find((c) => c.key === 'lat_g');
  assert.equal(col.finiteCount, 32);
  assert.equal(Number.isNaN(col.values[0]), true);
});

test('a constant channel is reported dead, not averaged into a number that looks measured', () => {
  const r = parse('generic-synthetic.csv');
  const gear = r.channels.find((c) => c.key === 'gear');
  assert.ok(gear, 'the gear column is in the inventory');
  assert.equal(gear.state, 'DEAD');
});

test('nothing is derived: no ride height from damper travel, no vertical g', () => {
  const r = parse('damper-only.csv');
  const ks = keys(r);
  assert.ok(ks.includes('damper_fl'));
  assert.ok(!ks.includes('rh_fl'), 'rh_fl must not be aliased from damper_fl');
  assert.ok(!ks.includes('vert_g'), 'vert_g must not be synthesised from damper travel');
});

test('MoTeC export: header found after the metadata preamble, units row read', () => {
  const r = parse('motec-export.csv');
  assert.equal(r.meta.headerLineNumber, 6);
  assert.equal(r.meta.unitsRowFound, true);
  const speed = r.channels.find((c) => c.key === 'speed');
  assert.equal(speed.unitStated, true);
  assert.ok(speed.max > 30 && speed.max < 70, 'km/h converted to m/s');
});

test('MoTeC export: "not available" and a non-numeric gear are missing values, not zeros', () => {
  const parsed = parseCsv(decodeBytes(fixture('motec-export.csv')).text, {
    index,
    maxColumns: 512,
    maxRows: 1_000_000,
  });
  const damper = parsed.columns.find((c) => c.key === 'damper_fl');
  assert.equal(Number.isNaN(damper.values[60]), true);
  const gear = parsed.columns.find((c) => c.key === 'gear');
  assert.equal(Number.isNaN(gear.values[0]), true);
  assert.equal(Number.isFinite(gear.values[20]), true);
});

test('AiM export: semicolons and decimal commas', () => {
  const r = parse('aim-rs3-export.csv');
  assert.equal(r.meta.delimiter, ';');
  const lat = r.channels.find((c) => c.key === 'lat_g');
  assert.ok(Math.abs(lat.max) > 0.5 && Math.abs(lat.max) < 2.5, `lat g read as ${lat.max}`);
  assert.equal(r.session.samples, 200);
});

test('VBOX: sections, standard channels, and the midnight rollover in the time column', () => {
  const r = parse('vbox-short.vbo');
  assert.equal(r.meta.format, 'vbo');
  assert.equal(r.session.samples, 40);
  assert.ok(r.session.durationSec > 3.5 && r.session.durationSec < 4.1, `span ${r.session.durationSec}`);
  const speed = r.channels.find((c) => c.key === 'speed');
  assert.ok(speed.max > 30 && speed.max < 45, 'velocity kmh converted to m/s');
  assert.ok(r.ignored.some((i) => i.raw === 'sats' || i.raw === 'satellites'));
});

test('UTF-16LE from Excel is decoded, not turned into mojibake', () => {
  const r = parse('utf16-le.csv');
  assert.equal(r.meta.encoding, 'UTF-16LE');
  assert.equal(r.session.samples, 3);
  assert.ok(keys(r).includes('lat_g'));
});

test('refusals name the format and the export path', () => {
  const bytes = new TextEncoder().encode('Time,Speed\n0,1\n');
  assert.throws(() => parseTelemetryFile(bytes, 'session.ld', contract), (e) => e.code === 'refused-format' && /MoTeC i2/.test(e.detail));
  assert.throws(() => parseTelemetryFile(bytes, 'run.xrk', contract), (e) => e.code === 'refused-format' && /Race Studio 3/.test(e.detail));
  assert.throws(() => parseTelemetryFile(bytes, 'race.ibt', contract), (e) => e.code === 'refused-format');
});

test('a zip renamed .csv is refused by its bytes', () => {
  const bytes = new Uint8Array([0x50, 0x4b, 0x03, 0x04, 0x14, 0x00, 0x00, 0x00]);
  assert.throws(() => parseTelemetryFile(bytes, 'log.csv', contract), (e) => e.code === 'refused-format');
});

test('a binary file is refused instead of being read as text', () => {
  assert.throws(() => parse('binary.csv'), (e) => e.code === 'binary');
});

test('a file with no time column is refused, with the header quoted back', () => {
  assert.throws(() => parse('no-time.csv'), (e) => e.code === 'no-time' && /Speed/.test(e.detail));
});

test('a file that names no channel is refused, not guessed at', () => {
  assert.throws(() => parse('not-telemetry.csv'), (e) => e.code === 'no-header');
});

test('the 50 MB cap is enforced before anything is parsed', () => {
  const big = new Uint8Array(51 * 1024 * 1024);
  assert.throws(() => parseTelemetryFile(big, 'huge.csv', contract), (e) => e.code === 'too-large');
});

test('header matching is exact: a longer name is not folded into a channel', () => {
  assert.equal(matchHeader('Damper FL Temp (mm)', index).key, null);
  assert.equal(matchHeader('Lat Accel Noise', index).key, null);
  assert.equal(matchHeader('Damper FL (mm)', index).key, 'damper_fl');
  assert.equal(matchHeader('GPS_LatAcc', index).key, 'lat_g');
});

test('an unknown unit is refused rather than assumed', () => {
  const m = matchHeader('Speed (furlongs/hour)', index);
  assert.equal(m.key, null);
  assert.match(m.problem, /not a unit/);
});

test('a stated unit wins over the bare alias', () => {
  assert.ok(Math.abs(matchHeader('Speed (km/h)', index).scale - 1 / 3.6) < 1e-9);
  assert.equal(matchHeader('Speed', index).scale, 1);
  assert.equal(matchHeader('Lat Accel (m/s2)', index).key, 'lat_g');
});

test('the friction envelope is computed from finite pairs only', () => {
  const r = parse('generic-synthetic.csv');
  assert.equal(r.envelope.available, true);
  assert.ok(r.envelope.peaks.resultant > r.envelope.peaks.lat);
  assert.ok(r.envelope.coverage < 100, 'the gap in lat_g must show in the coverage');
  assert.ok(r.envelope.envelope.length > 10);
});

test('without acceleration channels the envelope says why it is empty', () => {
  const r = parse('damper-only.csv');
  assert.equal(r.envelope.available, false);
  assert.match(r.envelope.reason, /neither a lateral nor a longitudinal/);
});

test('braking zones come from the data, and the trace covers the whole record', () => {
  const r = parse('generic-synthetic.csv');
  assert.equal(r.trace.available, true);
  assert.ok(r.trace.braking.length > 0);
  assert.ok(r.trace.max > r.trace.min);
});

test('the contract module in this page is the generated one', () => {
  const generated = JSON.parse(readFileSync(join(root, '../frontend/lib/channelContract.json'), 'utf8'));
  assert.deepEqual(CONTRACT, generated, 'run node scripts/sync-contract.mjs after regenerating the contract');
});

// The page's promise is that nothing leaves the tab, so it must make no request
// at all after loading. This pins that: no fetch, no XHR, no beacon, no socket,
// and no dynamic import of a URL. A data file fetched by the worker would show up
// in a network panel and make the sentence on the page false.
test('the page makes no network request after load', () => {
  const files = [
    'app.js',
    'parse-worker.js',
    'lib/parse.js',
    'lib/decode.js',
    'lib/csv.js',
    'lib/vbo.js',
    'lib/compute.js',
    'lib/channels.js',
  ];
  const banned = [/\bfetch\s*\(/, /\bXMLHttpRequest\b/, /\bsendBeacon\b/, /\bnew\s+WebSocket\b/, /\bimport\s*\(/];
  for (const rel of files) {
    const source = readFileSync(join(root, rel), 'utf8')
      .replace(/\/\*[\s\S]*?\*\//g, '')
      .replace(/(^|\s)\/\/.*$/gm, '');
    for (const pattern of banned) {
      assert.equal(pattern.test(source), false, `${rel} contains ${pattern} outside a comment`);
    }
  }
});
