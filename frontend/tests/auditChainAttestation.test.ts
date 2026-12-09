import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

// Source assertion, in the same shape as tests/caeTireLoadProvenance.test.ts: the page has to
// carry the server's sentence, because a verifier that only says "valid" is reassuring about a
// question it cannot answer. The behaviour behind it is covered server-side in
// tests/test_audit_governance_tamper_evident.py.
const page = readFileSync(path.resolve(process.cwd(), "app/audit/page.tsx"), "utf8");

describe("the audit page says what a valid chain does not attest", () => {
  it("types the attestation the server sends", () => {
    expect(page).toContain("attestation?: string | null");
  });

  it("renders it under the verification verdict", () => {
    expect(page).toContain("verification.attestation");
    expect(page).toContain('data-testid="chain-attestation"');
  });
});
