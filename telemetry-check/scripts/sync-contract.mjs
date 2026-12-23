/**
 * Generate the channel contract module this page imports.
 *
 * The contract is generated from the Python ontology
 * (src/suspensionlab/physics/telemetry_dataset.py -> scripts/export_channel_contract.py).
 * This page does not generate it and must not drift from it, so the copy is made
 * here and a test fails when the two differ.
 *
 * It is emitted as a JS module rather than a JSON file on purpose: a JSON file
 * would be fetched by the worker after the page has loaded, and this page says it
 * makes no network request after load. A static import is part of the page, so the
 * sentence stays true in a network panel.
 */
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
const source = join(here, '../../frontend/lib/channelContract.json');
const target = join(here, '../lib/channelContract.js');

const contract = JSON.parse(readFileSync(source, 'utf8'));
const body = `/**
 * Generated. Do not edit by hand.
 * Source: frontend/lib/channelContract.json, itself generated from
 * src/suspensionlab/physics/telemetry_dataset.py by scripts/export_channel_contract.py.
 * Regenerate with: node scripts/sync-contract.mjs
 */
export const CONTRACT = ${JSON.stringify(contract, null, 2)};

export default CONTRACT;
`;
writeFileSync(target, body);

// Read it back: a copy that does not parse is worse than no copy.
const check = readFileSync(target, 'utf8');
if (!check.includes('export const CONTRACT')) throw new Error('generated contract module is malformed');
console.log(`channel contract written to ${target} (${Object.keys(contract.channels).length} channels)`);
