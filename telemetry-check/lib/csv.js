/**
 * CSV reading for Telemetry Check.
 *
 * The rules that matter, and why:
 *
 * - A header is found by scanning for the line whose cells name channels we know.
 *   MoTeC i2 writes several metadata lines before its header, AiM writes its own
 *   preamble, and Excel exports start at line one. Nothing is assumed about which.
 * - A missing sample stays missing. It is never forward-filled and never zeroed:
 *   a zero that was not measured reads on the page as a measurement, and this page
 *   exists to avoid exactly that.
 * - A header we cannot place is reported, not guessed. Substring matching turns
 *   "damper_fl_temp" into a damper position, which is how a wrong number gets made.
 * - Units come from the file (a bracketed header unit or a units row). When the file
 *   states none, the column is read in the channel's canonical unit and the page says
 *   so on the number.
 */

import { matchHeader, isKnownHeader, normalizeToken, splitHeaderUnit } from './channels.js';

export class ParseError extends Error {
  constructor(code, message, detail = null) {
    super(message);
    this.name = 'ParseError';
    this.code = code;
    this.detail = detail;
  }
}

const MISSING_TOKENS = new Set(['', 'nan', '-nan', 'na', 'n/a', 'null', 'nil', 'none', 'not available', '-', '--', '---', '?']);

/** Split one CSV line, honouring double-quoted cells (which may contain the delimiter). */
export function splitCsvLine(line, delimiter) {
  if (line.indexOf('"') === -1) return line.split(delimiter);
  const out = [];
  let cur = '';
  let quoted = false;
  for (let i = 0; i < line.length; i += 1) {
    const ch = line[i];
    if (quoted) {
      if (ch === '"') {
        if (line[i + 1] === '"') {
          cur += '"';
          i += 1;
        } else quoted = false;
      } else cur += ch;
    } else if (ch === '"') {
      quoted = true;
    } else if (ch === delimiter) {
      out.push(cur);
      cur = '';
    } else cur += ch;
  }
  out.push(cur);
  return out;
}

function countOutsideQuotes(line, delimiter) {
  let n = 0;
  let quoted = false;
  for (let i = 0; i < line.length; i += 1) {
    const ch = line[i];
    if (ch === '"') quoted = !quoted;
    else if (!quoted && ch === delimiter) n += 1;
  }
  return n;
}

/** Pick the delimiter the file actually uses, from the lines near the top. */
export function detectDelimiter(lines) {
  const sample = lines.slice(0, 40).filter((l) => l.trim().length > 0);
  const candidates = ['\t', ';', ','];
  let best = { delimiter: ',', score: 0 };
  for (const delimiter of candidates) {
    const counts = sample.map((l) => countOutsideQuotes(l, delimiter)).filter((n) => n > 0);
    if (counts.length === 0) continue;
    const freq = new Map();
    for (const n of counts) freq.set(n, (freq.get(n) ?? 0) + 1);
    let modal = 0;
    let modalCount = 0;
    for (const [n, c] of freq) if (c > modalCount) [modal, modalCount] = [n, c];
    const consistency = modalCount / sample.length;
    const score = modal * consistency;
    if (score > best.score) best = { delimiter, score };
  }
  return best.delimiter;
}

function isNumericCell(cell) {
  const t = String(cell ?? '').trim();
  if (!t) return false;
  return /^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$/.test(t);
}

/**
 * Convert one cell to a number, or NaN when the file has no number there.
 * A comma decimal separator is only folded when the file is not comma-delimited.
 */
export function parseCell(cell, decimalComma) {
  let t = String(cell ?? '').trim();
  if (t.startsWith('"') && t.endsWith('"') && t.length > 1) t = t.slice(1, -1).trim();
  const lower = t.toLowerCase();
  if (MISSING_TOKENS.has(lower)) return NaN;
  if (decimalComma && t.indexOf(',') !== -1 && t.indexOf('.') === -1) t = t.replace(',', '.');
  // Some exporters write thousands separators: 1,234.5
  if (!decimalComma && /^[-+]?\d{1,3}(,\d{3})+(\.\d+)?$/.test(t)) t = t.replace(/,/g, '');
  const v = Number(t);
  return Number.isFinite(v) ? v : NaN;
}

/**
 * Find the header row: the line with the most cells naming channels we know.
 * Returns {lineIndex, cells, knownKeys} or null.
 */
export function findHeaderRow(lines, delimiter, index, scanLimit = 60) {
  let best = null;
  const limit = Math.min(lines.length, scanLimit);
  for (let i = 0; i < limit; i += 1) {
    const line = lines[i];
    if (!line || !line.trim()) continue;
    const cells = splitCsvLine(line, delimiter).map((c) => c.trim());
    if (cells.length < 2) continue;
    let known = 0;
    const keys = [];
    for (const cell of cells) {
      if (isKnownHeader(cell, index)) {
        known += 1;
        keys.push(normalizeToken(cell));
      }
    }
    if (known >= 2 && (!best || known > best.known)) best = { lineIndex: i, cells, known, keys };
  }
  return best;
}

/**
 * Parse a CSV/TSV telemetry export into columns of numbers.
 *
 * @param {string} text decoded file text
 * @param {object} opts {index, maxColumns, maxRows, budgetMs, now}
 */
export function parseCsv(text, opts) {
  const { index, maxColumns, maxRows, budgetMs = 20000, now = () => Date.now() } = opts;
  const started = now();
  const clean = text.replace(/^\uFEFF/, '');
  const allLines = clean.split(/\r?\n/);
  if (allLines.length < 2) {
    throw new ParseError('not-telemetry', 'That file has no rows to read.', 'It is a single line.');
  }

  const delimiter = detectDelimiter(allLines);
  const header = findHeaderRow(allLines, delimiter, index);
  if (!header) {
    const firstLine = (allLines.find((l) => l.trim()) ?? '').slice(0, 200);
    throw new ParseError(
      'no-header',
      'No row in this file names a channel this page knows, so there is nothing to read.',
      `First line: ${firstLine || '(empty file)'}`,
    );
  }

  const headerKeys = header.cells.map((cell) => {
    const m = matchHeader(cell, index);
    return m.key;
  });
  if (!headerKeys.includes('time')) {
    throw new ParseError(
      'no-time',
      'This file has no time column this page can name, and every reading on the page is plotted against time.',
      `Header found on line ${header.lineIndex + 1}: ${header.cells.join(delimiter)}`,
    );
  }
  if (header.cells.length > maxColumns) {
    throw new ParseError(
      'too-many-columns',
      `This file has ${header.cells.length} columns; this page reads up to ${maxColumns}.`,
      'Export only the channels you need, or export at a lower rate.',
    );
  }

  // The units row sits directly under the header when the exporter writes one:
  // same number of cells, and no numeric cell in it.
  let unitsRow = null;
  let dataStart = header.lineIndex + 1;
  const nextLine = allLines[dataStart];
  if (nextLine !== undefined && nextLine.trim()) {
    const cells = splitCsvLine(nextLine, delimiter).map((c) => c.trim());
    if (cells.length === header.cells.length && !cells.some((c) => isNumericCell(c))) {
      unitsRow = cells;
      dataStart = header.lineIndex + 2;
    }
  }

  const decimalComma = delimiter !== ',';

  // Count the data lines first so every column gets one allocation.
  let rowCount = 0;
  for (let i = dataStart; i < allLines.length; i += 1) {
    if (allLines[i] !== undefined && allLines[i].trim() !== '') rowCount += 1;
  }
  if (rowCount === 0) {
    throw new ParseError('no-rows', 'The header is there but no data row follows it.', null);
  }
  if (rowCount > maxRows) {
    throw new ParseError(
      'too-many-rows',
      `This file has ${rowCount.toLocaleString('en-US')} rows; this page reads up to ${maxRows.toLocaleString('en-US')}.`,
      'Select a single lap, drop unused channels, or export at a lower rate.',
    );
  }

  const columns = header.cells.map((raw, i) => {
    const fromUnitsRow = unitsRow && unitsRow[i] !== '' ? unitsRow[i] : null;
    // The unit the file states can be in the header ("Speed (km/h)") or in the
    // units row; whichever it is, the inventory shows it.
    const statedUnit = fromUnitsRow ?? splitHeaderUnit(raw).unitRaw ?? null;
    const match = matchHeader(raw, index, fromUnitsRow);
    return {
      raw,
      statedUnit,
      key: match.key,
      unit: match.unit,
      scale: match.scale,
      unitStated: match.unitStated,
      problem: match.problem,
      values: new Float64Array(rowCount).fill(NaN),
      finiteCount: 0,
      firstValues: [],
    };
  });

  let nonNumericRows = 0;
  let row = 0;
  for (let i = dataStart; i < allLines.length; i += 1) {
    const line = allLines[i];
    if (line === undefined || line.trim() === '') continue;
    const cells = splitCsvLine(line, delimiter);
    let numericCells = 0;
    for (let c = 0; c < columns.length; c += 1) {
      const v = parseCell(cells[c], decimalComma);
      if (Number.isFinite(v)) {
        columns[c].values[row] = v * columns[c].scale;
        columns[c].finiteCount += 1;
        numericCells += 1;
        if (columns[c].firstValues.length < 3) columns[c].firstValues.push(v);
      }
    }
    if (numericCells === 0) nonNumericRows += 1;
    row += 1;
    if ((row & 0x3fff) === 0 && now() - started > budgetMs) {
      throw new ParseError(
        'too-slow',
        'This file took longer than 20 seconds to read, so the page stopped.',
        'Try exporting a single lap, or fewer channels.',
      );
    }
  }

  return {
    format: 'csv',
    delimiter,
    headerLineNumber: header.lineIndex + 1,
    unitsRowFound: Boolean(unitsRow),
    columns,
    rowCount,
    nonNumericRows,
  };
}
