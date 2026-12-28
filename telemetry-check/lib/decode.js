/**
 * Bytes -> text, and the refusals.
 *
 * Exports come out of Windows tools in whatever encoding that tool felt like:
 * UTF-8 with a BOM, UTF-8 without one, UTF-16LE (Excel's "Unicode text"), or
 * cp1252 with a degree sign in a tyre temperature header. Reading them all as
 * UTF-8 turns headers into mojibake and silently loses columns, so the encoding
 * is detected from the bytes and reported on the page.
 */

export const MAX_FILE_BYTES = 50 * 1024 * 1024;
export const MAX_COLUMNS = 512;
export const MAX_ROWS = 1_000_000;
export const PARSE_BUDGET_MS = 20_000;

/** Formats this page refuses, with the export path that produces something it reads. */
export const REFUSALS = {
  ld: {
    label: 'MoTeC binary log (.ld)',
    reason:
      'MoTeC does not publish the .ld layout, so this page does not read it. Open the log in MoTeC i2 and use File > Export > CSV, then drop that CSV here.',
  },
  ldx: {
    label: 'MoTeC binary log (.ldx)',
    reason: 'Open it in MoTeC i2 and use File > Export > CSV, then drop that CSV here.',
  },
  xrk: {
    label: 'AiM Race Studio binary log (.xrk)',
    reason:
      'AiM does not publish the .xrk layout, so this page does not read it. In Race Studio 3, right-click the session and export it as CSV, then drop that CSV here.',
  },
  xrz: {
    label: 'AiM Race Studio binary log (.xrz)',
    reason: 'In Race Studio 3, right-click the session and export it as CSV, then drop that CSV here.',
  },
  drk: {
    label: 'AiM binary log (.drk)',
    reason: 'Export it from Race Studio as CSV, then drop that CSV here.',
  },
  ibt: {
    label: 'iRacing telemetry (.ibt)',
    reason:
      'That is simulator telemetry, not a logged car. This page reads files from a real logger: a CSV export from MoTeC i2 or AiM Race Studio 3, a generic CSV, or a Racelogic .vbo.',
  },
  mat: {
    label: 'MATLAB data file (.mat)',
    reason: 'Export the channels you want as CSV from MATLAB, then drop that CSV here.',
  },
  mldatx: {
    label: 'Simulink data file (.mldatx)',
    reason: 'Export the signals as CSV, then drop that CSV here.',
  },
  zip: { label: 'Compressed archive', reason: 'Unzip it and drop the telemetry file itself.' },
  gz: { label: 'Compressed archive', reason: 'Unzip it and drop the telemetry file itself.' },
  rar: { label: 'Compressed archive', reason: 'Unzip it and drop the telemetry file itself.' },
  '7z': { label: 'Compressed archive', reason: 'Unzip it and drop the telemetry file itself.' },
};

export function extensionOf(name) {
  const m = String(name ?? '').toLowerCase().match(/\.([a-z0-9]+)$/);
  return m ? m[1] : '';
}

export function refusalFor(name) {
  return REFUSALS[extensionOf(name)] ?? null;
}

function startsWith(bytes, signature) {
  if (bytes.length < signature.length) return false;
  for (let i = 0; i < signature.length; i += 1) if (bytes[i] !== signature[i]) return false;
  return true;
}

export function isGzip(bytes) {
  return startsWith(bytes, [0x1f, 0x8b]);
}

export function isZip(bytes) {
  return startsWith(bytes, [0x50, 0x4b, 0x03, 0x04]);
}

/**
 * Decode a telemetry file. Returns the text and the encoding it was read in.
 * UTF-8 is tried strictly first: a byte that is not valid UTF-8 means the file
 * was written by a Windows tool in a legacy code page, and cp1252 is the
 * fallback that keeps degree signs and accented team names readable.
 */
export function decodeBytes(bytes) {
  const u8 = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  if (u8.length === 0) return { text: '', encoding: 'empty' };

  // UTF-16LE with BOM: FF FE, or the tell-tale interleaved zero byte.
  if (u8.length >= 2 && u8[0] === 0xff && u8[1] === 0xfe) {
    return { text: new TextDecoder('utf-16le').decode(u8.subarray(2)), encoding: 'UTF-16LE' };
  }
  if (u8.length >= 2 && u8[0] === 0xfe && u8[1] === 0xff) {
    return { text: new TextDecoder('utf-16be').decode(u8.subarray(2)), encoding: 'UTF-16BE' };
  }
  if (u8.length >= 2 && u8[0] !== 0 && u8[1] === 0) {
    // No BOM but every other byte is zero in the first few hundred bytes.
    const probe = Math.min(u8.length, 512);
    let zeros = 0;
    for (let i = 1; i < probe; i += 2) if (u8[i] === 0) zeros += 1;
    if (zeros > probe / 4) {
      return { text: new TextDecoder('utf-16le').decode(u8), encoding: 'UTF-16LE (no BOM)' };
    }
  }

  // UTF-8 with BOM.
  if (u8.length >= 3 && u8[0] === 0xef && u8[1] === 0xbb && u8[2] === 0xbf) {
    try {
      return { text: new TextDecoder('utf-8', { fatal: true }).decode(u8.subarray(3)), encoding: 'UTF-8 with BOM' };
    } catch {
      return { text: new TextDecoder('windows-1252').decode(u8.subarray(3)), encoding: 'windows-1252' };
    }
  }

  try {
    return { text: new TextDecoder('utf-8', { fatal: true }).decode(u8), encoding: 'UTF-8' };
  } catch {
    return { text: new TextDecoder('windows-1252').decode(u8), encoding: 'windows-1252' };
  }
}

/** True when the bytes look like a binary file rather than a text export. */
export function looksBinary(u8) {
  const probe = Math.min(u8.length, 4096);
  let control = 0;
  for (let i = 0; i < probe; i += 1) {
    const b = u8[i];
    if (b === 0) return true;
    if (b < 9 || (b > 13 && b < 32)) control += 1;
  }
  return control > probe / 20;
}
