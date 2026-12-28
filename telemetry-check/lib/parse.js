/**
 * One entry point: bytes + a file name -> the page's result, or a refusal that
 * says what the file is and what to do instead.
 */

import {
  MAX_COLUMNS,
  MAX_FILE_BYTES,
  MAX_ROWS,
  PARSE_BUDGET_MS,
  decodeBytes,
  extensionOf,
  isGzip,
  isZip,
  looksBinary,
  refusalFor,
} from './decode.js';
import { ParseError, parseCsv } from './csv.js';
import { parseVbo } from './vbo.js';
import { buildIndex } from './channels.js';
import { buildResult } from './compute.js';

export { ParseError };

export function formatBytes(n) {
  if (!Number.isFinite(n)) return '';
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

/**
 * @param {Uint8Array} bytes
 * @param {string} name
 * @param {object} contract parsed channelContract.json
 * @param {object} [opts] {now, budgetMs}
 */
export function parseTelemetryFile(bytes, name, contract, opts = {}) {
  const now = opts.now ?? (() => Date.now());
  const budgetMs = opts.budgetMs ?? PARSE_BUDGET_MS;
  const size = bytes.byteLength;

  if (size === 0) {
    throw new ParseError('empty', 'That file is empty.', null);
  }
  if (size > MAX_FILE_BYTES) {
    throw new ParseError(
      'too-large',
      `That file is ${formatBytes(size)}; this page reads up to 50 MB.`,
      'Export a single lap, drop unused channels, or export at a lower rate. The paid product has the same 50 MB ceiling, so this page never promises more than it does.',
    );
  }

  const refusal = refusalFor(name);
  if (refusal) {
    throw new ParseError('refused-format', `${refusal.label}: this page does not read that format.`, refusal.reason);
  }
  if (isGzip(bytes) || isZip(bytes)) {
    throw new ParseError(
      'refused-format',
      'That file is a compressed archive, whatever its name says.',
      'Unzip it and drop the telemetry file itself.',
    );
  }

  const { text, encoding } = decodeBytes(bytes);
  if (!text.trim()) {
    throw new ParseError('empty', 'That file has no readable text in it.', null);
  }
  if (!encoding.startsWith('UTF-16') && looksBinary(bytes)) {
    throw new ParseError(
      'binary',
      'That file is binary, not a text export, and this page only reads text exports.',
      'Export the log as CSV from the tool that recorded it, or drop the original .vbo.',
    );
  }

  const index = buildIndex(contract);
  const ext = extensionOf(name);
  const looksVbo = /^\s*(File created on|\[header\])/m.test(text.slice(0, 4000)) && /\[data\]/.test(text);
  const format = ext === 'vbo' || (ext !== 'csv' && ext !== 'tsv' && looksVbo) || (ext === 'csv' && looksVbo) ? 'vbo' : 'csv';

  const parsed =
    format === 'vbo'
      ? parseVbo(text, { index, maxColumns: MAX_COLUMNS, maxRows: MAX_ROWS, budgetMs, now })
      : parseCsv(text, { index, maxColumns: MAX_COLUMNS, maxRows: MAX_ROWS, budgetMs, now });

  const result = buildResult(parsed, { name, sizeBytes: size, encoding });
  result.meta.format = parsed.format;
  return result;
}
