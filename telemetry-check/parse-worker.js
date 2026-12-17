/**
 * Parse worker. The file is read here and never leaves the tab: no upload, no
 * fetch of the file, no storage. The worker exists so a large export cannot
 * freeze the page while it is being read.
 */

import { ParseError, parseTelemetryFile } from './lib/parse.js';

let contractPromise = null;

function loadContract() {
  if (!contractPromise) {
    contractPromise = fetch(new URL('./lib/channelContract.json', import.meta.url)).then((r) => {
      if (!r.ok) throw new Error(`channel contract could not be loaded (${r.status})`);
      return r.json();
    });
  }
  return contractPromise;
}

self.onmessage = async (event) => {
  const { id, bytes, name } = event.data ?? {};
  const started = Date.now();
  try {
    const contract = await loadContract();
    const result = parseTelemetryFile(new Uint8Array(bytes), name, contract);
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
