/**
 * Parse worker. The file is read here and never leaves the tab: no upload, no
 * fetch of the file, no storage. The worker exists so a large export cannot
 * freeze the page while it is being read.
 *
 * The channel contract is a static import, not a fetched JSON file, so the page
 * issues no network request of any kind after it has loaded.
 */

import { ParseError, parseTelemetryFile } from './lib/parse.js';
import { CONTRACT } from './lib/channelContract.js';

self.onmessage = (event) => {
  const { id, bytes, name } = event.data ?? {};
  const started = Date.now();
  try {
    const result = parseTelemetryFile(new Uint8Array(bytes), name, CONTRACT);
    result.meta.parseMs = Date.now() - started;
    self.postMessage({ id, ok: true, result });
  } catch (error) {
    const isParse = error instanceof ParseError;
    self.postMessage({
      id,
      ok: false,
      error: {
        code: isParse ? error.code : 'failed',
        message: isParse ? error.message : `This file could not be read: ${error?.message ?? 'unknown error'}`,
        detail: isParse ? error.detail : null,
      },
    });
  }
};
