import { describe, expect, it } from "vitest";
import {
  LEGACY_PARAMS_REASON,
  LEGACY_PAYLOAD_REASON,
  LEGACY_RESULT_REASON,
  MISSING_REFERENCES_REASON,
  NO_ARTIFACT_REASON,
  NO_INPUT_LINEAGE,
  recipientProvenanceBadge,
  reportedInputLineage,
} from "../lib/reportProvenance";

/**
 * The recipient's page used to have two states, so a share the server executed with no
 * artifact hash was labelled "CLIENT-ASSERTED UNVERIFIED DATA" to the person holding the
 * link. These assertions are about what that person is told.
 */
describe("what the recipient of a share link is told", () => {
  it("says verified only when the signature holds and nothing was tampered with", () => {
    const badge = recipientProvenanceBadge({ status: "verified", signature_valid: true, tamper_detected: false });
    expect(badge.kind).toBe("verified");
    expect(badge.label).toBe("CRYPTOGRAPHICALLY VERIFIED SIMULATION");
  });

  it("says tampered when the stored signature does not match", () => {
    expect(recipientProvenanceBadge({ status: "verified", signature_valid: false }).kind).toBe("tampered");
    expect(recipientProvenanceBadge({ status: "verified", signature_valid: true, tamper_detected: true }).kind).toBe(
      "tampered",
    );
  });

  it("reads TAMPER for a payload that was altered after it was written", () => {
    // The reader's answer for an altered payload: the row still says verified, the signature no
    // longer holds and the payload does not match it. What the recipient must read is TAMPER,
    // not the unsealed wording that a record without a seal gets.
    const badge = recipientProvenanceBadge({
      status: "verified",
      signature_valid: false,
      tamper_detected: true,
    });
    expect(badge.kind).toBe("tampered");
    expect(badge.label).toMatch(/TAMPER/);
    expect(badge.kind).not.toBe("unsealed_server_run");
  });

  it("does not call a server-executed run client-asserted just because the seal is missing", () => {
    const badge = recipientProvenanceBadge({
      status: "unverified_no_artifact",
      signature_valid: true,
      tamper_detected: false,
    });
    expect(badge.kind).toBe("unsealed_server_run");
    expect(badge.label).toBe("SERVER-EXECUTED, NOT SEALED");
    expect(badge.label).not.toMatch(/CLIENT-ASSERTED/);
    // The reader is told the contents are not theirs, and why the file is not sealed.
    expect(badge.reason).toContain("not client-supplied");
    expect(badge.reason).toMatch(/artifact hash/i);
  });

  it("does not accuse a record written before the params hash covered its own params", () => {
    const badge = recipientProvenanceBadge({
      status: "unverified_legacy_params",
      signature_valid: false,
      tamper_detected: false,
    });
    expect(badge.kind).toBe("unsealed_server_run");
    expect(badge.label).not.toMatch(/TAMPER/);
    expect(badge.kind === "unsealed_server_run" && badge.reason).toBe(LEGACY_PARAMS_REASON);
  });

  it("gives each unproven record its own reason, and none of them the tamper wording", () => {
    const result = recipientProvenanceBadge({ status: "unverified_legacy_result" });
    const payload = recipientProvenanceBadge({ status: "unverified_legacy_payload" });
    expect(result.kind).toBe("unsealed_server_run");
    expect(payload.kind).toBe("unsealed_server_run");
    expect(result.kind === "unsealed_server_run" && result.reason).toBe(LEGACY_RESULT_REASON);
    expect(payload.kind === "unsealed_server_run" && payload.reason).toBe(LEGACY_PAYLOAD_REASON);
    for (const badge of [result, payload]) {
      expect(badge.label).not.toMatch(/TAMPER/);
      expect(badge.reason).not.toMatch(/tamper|compromis|invalid signature/i);
    }
  });

  it("never accuses a client-asserted share of tampering", () => {
    // A share whose contents the client supplied could not be checked against hashes that never
    // described it, and that used to be painted red.
    const badge = recipientProvenanceBadge({
      status: "client-asserted",
      signature_valid: null,
      tamper_detected: false,
    });
    expect(badge.kind).toBe("client_asserted");
    expect(badge.label).not.toMatch(/TAMPER/);
  });

  it("still says client-asserted for content the client supplied", () => {
    const badge = recipientProvenanceBadge({ status: "client-asserted" });
    expect(badge.kind).toBe("client_asserted");
    expect(badge.label).toBe("CLIENT-ASSERTED UNVERIFIED DATA");
    expect(badge.kind === "client_asserted" && badge.reason).toContain("supplied by the client");
  });

  it("does not call a server-executed run client-asserted because a reference is missing", () => {
    // The demo link a new trial opens: the server executed the run, sealed it, and the run has no
    // tyre and no telemetry reference. The reader used to be told the engine had not made it.
    const badge = recipientProvenanceBadge({
      status: "server_executed_missing_references",
      signature_valid: true,
      tamper_detected: false,
    });
    expect(badge.kind).toBe("server_executed_reference_gap");
    expect(badge.label).toBe("SERVER-EXECUTED, REFERENCES INCOMPLETE");
    expect(badge.label).not.toMatch(/CLIENT-ASSERTED/);
    expect(badge.reason).toContain("not client-supplied");
    expect(badge.kind === "server_executed_reference_gap" && badge.reason).toBe(MISSING_REFERENCES_REASON);
    expect(badge.reason).not.toMatch(/tamper|compromis|invalid signature/i);
  });

  it("keeps the two server-executed states apart, so neither borrows the other's words", () => {
    const noArtifact = recipientProvenanceBadge({ status: "unverified_no_artifact", signature_valid: true });
    const gap = recipientProvenanceBadge({ status: "server_executed_missing_references", signature_valid: true });
    expect(noArtifact.kind).not.toBe(gap.kind);
    expect(gap.kind === "server_executed_reference_gap" && gap.reason).not.toBe(NO_ARTIFACT_REASON);
    expect(noArtifact.kind === "unsealed_server_run" && noArtifact.reason).not.toBe(MISSING_REFERENCES_REASON);
  });

  it("treats a share with no provenance at all as client-asserted, not verified", () => {
    expect(recipientProvenanceBadge(undefined).kind).toBe("client_asserted");
    expect(recipientProvenanceBadge({}).kind).toBe("client_asserted");
  });

  it("does not print a fingerprint of an empty object as a run's input lineage", () => {
    // sha256("{}") is what the trial seed wrote for a run with no input profile, and the page
    // printed it under "SHA-256 Input Lineage Fingerprint".
    expect(reportedInputLineage(null)).toBe(NO_INPUT_LINEAGE);
    expect(reportedInputLineage("")).toBe(NO_INPUT_LINEAGE);
    expect(reportedInputLineage("   ")).toBe(NO_INPUT_LINEAGE);
    const real = "d29ad534ccb83c028e768550168cb4e20d485dcb92a7879446590518694f2e6a";
    expect(reportedInputLineage(real)).toBe(real);
    expect(NO_INPUT_LINEAGE).toMatch(/NOT RECORDED/);
    expect(NO_INPUT_LINEAGE).not.toMatch(/[0-9a-f]{32}/);
  });

  it("uses the same reason the sender's side states, so the two ends agree", () => {
    const badge = recipientProvenanceBadge({ status: "unverified_no_artifact" });
    expect(badge.kind === "unsealed_server_run" && badge.reason).toBe(NO_ARTIFACT_REASON);
  });
});
