/**
 * Racelogic .vbo reading, to the published format:
 * https://developers.racelogic.co.uk/Portal/Tutorials/tutorialVBOfilestructure.html
 *
 * A .vbo is a text file of bracketed sections. [header] lists the logged channels
 * one per line; [channel units] carries one line per non-standard channel, in the
 * same order, blanks allowed; [column names] gives the display name of each column;
 * [data] is whitespace-separated rows.
 *
 * The standard channels are special: they carry their own units in the name
 * ("velocity kmh", "lat accel g") and have no entry in [channel units]. Time is
 * written as hhmmss.sss, so it is converted to seconds here, with the midnight
 * rollover handled rather than producing a negative step.
 */

import { matchHeader, normalizeToken } from './channels.js';
import { ParseError } from './csv.js';

/** VBO standard channels that carry a channel this page reads. */
const STANDARD_TO_CHANNEL = [
  { match: /^velocity\s+km\/?h$/i, key: 'speed', scale: 1 / 3.6 },
  { match: /^velocity\s+mph$/i, key: 'speed', scale: 0.44704 },
  { match: /^velocity\s+knots$/i, key: 'speed', scale: 0.514444 },
  { match: /^velocity\s+m\/s$/i, key: 'speed', scale: 1 },
  { match: /^velocity$/i, key: 'speed', scale: 1 / 3.6 }, // VBO default is km/h
  { match: /^(lat accel g|latacc|gps_latacc|lateral accel \(yaw sensor\))$/i, key: 'lat_g', scale: 1 },
  { match: /^(long accel g|longacc|gps_longacc)$/i, key: 'long_g', scale: 1 },
  { match: /^distance m$/i, key: 'distance', scale: 1 },
  { match: /^distance feet$/i, key: 'distance', scale: 0.3048 },
  { match: /^yaw rate deg\/s$|^yaw rate$|^yaw_rate$|^yaw_rate deg\/s$/i, key: 'yaw_rate', scale: 1 },
  { match: /^yaw rate rad\/s$/i, key: 'yaw_rate', scale: 57.29577951308232 },
];

/** Standard channels this page reads no value from, listed so the page can say why. */
const STANDARD_IGNORED = new Set([
  'satellites',
  'gps_sats',
  'glonass_sats',
  'latitude',
  'longitude',
  'heading',
  'height',
  'vertical velocity kmh',
  'vertical velocity mph',
  'vertical velocity knots',
  'vertical velocity m/s',
  'dgps status',
  'solution type',
  'avifileindex',
  'avisynctime',
  'event 1 time',
  'trigger event time in clock counts',
  'velocity quality',
  'velocity quality mph',
  'velocity quality knots',
  'velocity quality m/s',
  'lat acc calc',
  'long acc calc',
  'radius of turn',
  'relative height',
  'centre line deviation',
  'absolute heading',
  'x position in metres',
  'y position in metres',
  'x position in feet',
  'y position in feet',
  'gps distance from the start point in metres',
  'gps distance from the start point in feet',
  'incremental time in seconds',
]);

function isStandard(name) {
  const lower = name.trim().toLowerCase();
  if (lower === 'time') return true;
  if (STANDARD_IGNORED.has(lower)) return true;
  return STANDARD_TO_CHANNEL.some((s) => s.match.test(name.trim()));
}

/** Split the file into sections. The first line (date & time) is not a section. */
export function splitSections(text) {
  const lines = text.replace(/^\uFEFF/, '').split(/\r?\n/);
  const sections = [];
  let current = null;
  for (const line of lines) {
    const m = line.match(/^\s*\[([^\]]+)\]\s*$/);
    if (m) {
      current = { name: m[1].trim().toLowerCase(), lines: [] };
      sections.push(current);
    } else if (current) {
      current.lines.push(line);
    }
  }
  return sections;
}

/** hhmmss.sss -> seconds since midnight. */
export function clockToSeconds(token) {
  const t = String(token).trim();
  if (!/^\d{6}(\.\d+)?$/.test(t)) {
    const v = Number(t);
    return Number.isFinite(v) ? v : NaN;
  }
  const hours = Number(t.slice(0, 2));
  const minutes = Number(t.slice(2, 4));
  const seconds = Number(t.slice(4));
  return hours * 3600 + minutes * 60 + seconds;
}

export function parseVbo(text, opts) {
  const { index, maxColumns, maxRows, budgetMs = 20000, now = () => Date.now() } = opts;
  const started = now();
  const sections = splitSections(text);
  const byName = new Map(sections.map((s) => [s.name, s]));
  const headerSection = byName.get('header');
  const dataSection = byName.get('data');
  if (!headerSection || !dataSection) {
    throw new ParseError(
      'not-vbo',
      'This file does not have the [header] and [data] sections a .vbo needs.',
      'A Racelogic .vbo is a text file with bracketed sections. This one is missing one of them.',
    );
  }

  const headerNames = headerSection.lines.map((l) => l.trim()).filter((l) => l.length > 0);
  if (headerNames.length < 2) {
    throw new ParseError('not-vbo', 'The [header] section of this file lists no channels.', null);
  }
  if (headerNames.length > maxColumns) {
    throw new ParseError(
      'too-many-columns',
      `This file has ${headerNames.length} channels; this page reads up to ${maxColumns}.`,
      null,
    );
  }

  const unitsLines = byName.get('channel units')?.lines ?? [];
  const columnNameLine = byName.get('column names')?.lines.find((l) => l.trim()) ?? '';
  const displayNames = columnNameLine.trim().split(/\s+/).filter(Boolean);

  // [channel units] carries one line per NON-standard channel, in header order.
  let unitCursor = 0;
  const columns = headerNames.map((name, i) => {
    const raw = displayNames[i] ?? name;
    const lower = name.trim().toLowerCase();

    if (lower === 'time') {
      return { raw, statedUnit: 'hhmmss', key: 'time', unit: 's', scale: 1, unitStated: true, problem: null, values: null, finiteCount: 0, firstValues: [], clock: true };
    }

    const standard = STANDARD_TO_CHANNEL.find((s) => s.match.test(name.trim()));
    if (standard) {
      return {
        raw,
        statedUnit: name.trim(),
        key: standard.key,
        unit: null,
        scale: standard.scale,
        unitStated: true,
        problem: null,
        values: null,
        finiteCount: 0,
        firstValues: [],
      };
    }
    if (isStandard(name)) {
      return { raw, statedUnit: null, key: null, unit: null, scale: 1, unitStated: false, problem: 'standard VBO channel this page does not show', values: null, finiteCount: 0, firstValues: [], ignored: true };
    }

    // A non-standard channel: its unit, if any, is the next non-consumed line.
    const stated = unitsLines[unitCursor] !== undefined ? String(unitsLines[unitCursor]).trim() : null;
    unitCursor += 1;
    const match = matchHeader(name, index, stated || null);
    return {
      raw,
      statedUnit: stated || null,
      key: match.key,
      unit: match.unit,
      scale: match.scale,
      unitStated: match.unitStated,
      problem: match.problem,
      values: null,
      finiteCount: 0,
      firstValues: [],
    };
  });

  const timeIndex = columns.findIndex((c) => c.key === 'time');
  if (timeIndex === -1) {
    throw new ParseError('no-time', 'This .vbo has no time channel, so nothing on the page could be plotted against time.', null);
  }

  const dataLines = dataSection.lines.filter((l) => l.trim().length > 0);
  if (dataLines.length === 0) {
    throw new ParseError('no-rows', 'The [data] section of this file is empty.', null);
  }
  if (dataLines.length > maxRows) {
    throw new ParseError(
      'too-many-rows',
      `This file has ${dataLines.length.toLocaleString('en-US')} samples; this page reads up to ${maxRows.toLocaleString('en-US')}.`,
      'Export a shorter session or a lower rate.',
    );
  }

  const rowCount = dataLines.length;
  for (const col of columns) col.values = new Float64Array(rowCount).fill(NaN);

  for (let r = 0; r < rowCount; r += 1) {
    const cells = dataLines[r].trim().split(/\s+/);
    for (let c = 0; c < columns.length; c += 1) {
      const col = columns[c];
      const token = cells[c];
      if (token === undefined) continue;
      const raw = col.clock ? clockToSeconds(token) : Number(token);
      const v = Number.isFinite(raw) ? raw * (col.scale ?? 1) : NaN;
      if (Number.isFinite(v)) {
        col.values[r] = v;
        col.finiteCount += 1;
        if (col.firstValues.length < 3) col.firstValues.push(v);
      }
    }
    if ((r & 0x3fff) === 0 && now() - started > budgetMs) {
      throw new ParseError('too-slow', 'This file took longer than 20 seconds to read, so the page stopped.', null);
    }
  }

  // hhmmss wraps at midnight: unwrap it so the time axis keeps rising.
  const t = columns[timeIndex].values;
  let dayOffset = 0;
  let prev = NaN;
  for (let i = 0; i < t.length; i += 1) {
    const raw = t[i];
    if (!Number.isFinite(raw)) continue;
    if (Number.isFinite(prev) && raw + dayOffset < prev - 43200) dayOffset += 86400;
    const unwrapped = raw + dayOffset;
    t[i] = unwrapped;
    prev = unwrapped;
  }

  return {
    format: 'vbo',
    delimiter: 'whitespace',
    headerLineNumber: null,
    unitsRowFound: unitsLines.length > 0,
    columns,
    rowCount,
    nonNumericRows: 0,
  };
}

export { STANDARD_IGNORED, STANDARD_TO_CHANNEL, normalizeToken };
