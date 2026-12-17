/**
 * Copy the generated channel contract from the frontend into this page.
 *
 * The contract is generated from the Python ontology
 * (src/suspensionlab/physics/telemetry_dataset.py -> scripts/export_channel_contract.py).
 * This page does not generate it and must not drift from it, so the copy is made
 * here and a test fails when the two differ.
 */
import { copyFileSync, readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
const source = join(here, '../../frontend/lib/channelContract.json');
const target = join(here, '../lib/channelContract.json');

const before = (() => {
  try {
    return readFileSync(target, 'utf8');
  } catch {
    return null;
  }
})();
const incoming = readFileSync(source, 'utf8');

if (before === incoming) {
  console.log('channel contract already current');
} else {
  copyFileSync(source, target);
  console.log('channel contract copied from frontend/lib/channelContract.json');
}

// Fail loudly if the file we just wrote is not valid JSON, so a broken copy is
// caught here rather than in the browser.
JSON.parse(readFileSync(target, 'utf8'));
writeFileSync(target, readFileSync(target, 'utf8'));
