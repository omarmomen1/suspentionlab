/**
 * The password card says, truthfully, that changing the password ends every session. It was silent on
 * API keys, which survive a password change by design - revoking them would break an integration
 * someone set up on purpose - so a reader could not tell whether their keys were affected.
 *
 * The line lives inside the API Keys panel, which renders only when that tab is active and the studio
 * is not in compact mode. This suite has no DOM harness to drive a tab click, so the assertion is on
 * the page source; it fails if the sentence is dropped, and it is not pretending to be a render test.
 */
import { describe, expect, it } from "vitest";
import fs from "node:fs";
import path from "node:path";

const page = fs.readFileSync(path.join(import.meta.dirname, "..", "app", "settings", "page.tsx"), "utf8");

describe("the API Keys tab says what a password change does to keys", () => {
  it("states that keys survive a password change and are revoked separately", () => {
    expect(page).toContain('data-testid="api-keys-password-note"');
    expect(page).toContain("Changing your password does not revoke these keys");
    expect(page).toContain("Revoke a key here when you want it to stop.");
  });

  it("sits inside the API Keys panel, not somewhere else on the page", () => {
    const apiKeys = page.indexOf('isShown("api-keys")');
    const note = page.indexOf('data-testid="api-keys-password-note"');
    const billing = page.indexOf('isShown("billing")');
    expect(apiKeys).toBeGreaterThan(-1);
    expect(note).toBeGreaterThan(apiKeys);
    expect(note).toBeGreaterThan(billing);
  });
});
