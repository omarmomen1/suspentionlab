/**
 * lib/reportProvenance.ts — what the person holding a share link is told about it.
 *
 * The sender's page learned this rule when #445 landed: a share with no artifact hash
 * cannot be hash-sealed, whatever its stored provenance says, and the server derives
 * `unverified_no_artifact` for exactly that case (core/share_provenance.py). The
 * recipient's page was never updated, so it had two states, verified and everything
 * else, and a run the server executed itself, whose only defect was a missing artifact
 * hash, was shown to the reader as "CLIENT-ASSERTED UNVERIFIED DATA". That tells the
 * person holding the link the contents came from the client, which is false.
 *
 * Three states, not two. The rule lives here so it can be asserted without a browser.
 */

export interface ShareProvenanceView {
  status?: string | null;
  signature_valid?: boolean | null;
  tamper_detected?: boolean | null;
}

export type RecipientBadge =
  | { kind: "verified"; label: string; reason: string }
  | { kind: "tampered"; label: string; reason: string }
  | { kind: "unsealed_server_run"; label: string; reason: string }
  | { kind: "server_executed_reference_gap"; label: string; reason: string }
  | { kind: "client_asserted"; label: string; reason: string };

/** Why a record written before the params_hash fix can carry no provable seal. */
export const LEGACY_PARAMS_REASON =
  "This record was created before the report hash covered its own parameters, so the parameters " +
  "cannot be checked against it. Nothing here says the contents moved.";

/** Why a record written before the result hash covered its own results can carry no seal. */
export const LEGACY_RESULT_REASON =
  "This record was created before the report hash covered its own results, so the results cannot " +
  "be checked against it. Nothing here says the contents moved.";

/** Both columns predate the seal covering its own payload. */
export const LEGACY_PAYLOAD_REASON =
  "This record was created before the report hash covered its own parameters and results, so " +
  "neither can be checked against it. Nothing here says the contents moved.";

/**
 * Why a server-executed run can read as unproven without the reader being told the engine did
 * not make it. A trial's seeded run carries no tyre reference and no telemetry reference, so the
 * report cannot be tied to a dataset. That is a gap in the run's lineage, not in who ran it, and
 * the sentence the recipient reads has to say which of the two they have.
 */
export const MISSING_REFERENCES_REASON =
  "This run was executed by the server, and its contents are the engine's own output. Some " +
  "reference metadata is not set on the run (a tyre or telemetry reference, for example), so the " +
  "report cannot be tied to a specific dataset. The contents are not client-supplied.";

/** Why a server-executed share can carry no seal. The sender reads the same fact. */
export const NO_ARTIFACT_REASON =
  "This run was executed by the server, but no artifact hash is on record for it, so the " +
  "file's integrity cannot be proved from this link. The contents are not client-supplied.";

export function recipientProvenanceBadge(prov: ShareProvenanceView | undefined): RecipientBadge {
  const isVerified = prov?.status === "verified" && prov?.signature_valid === true && !prov?.tamper_detected;
  if (isVerified) {
    return {
      kind: "verified",
      label: "CRYPTOGRAPHICALLY VERIFIED SIMULATION",
      reason: "The stored signature matches the hashes it covers and the payload still matches them.",
    };
  }

  // Unsealed and unproven states are answered before tampering, because a link that carries no
  // seal cannot be accused of breaking one. The server sets tamper_detected only when a hash
  // recorded over this payload disagrees with it, so this order is the second line of defence
  // rather than the first.
  if (prov?.status === "unverified_no_artifact") {
    return { kind: "unsealed_server_run", label: "SERVER-EXECUTED, NOT SEALED", reason: NO_ARTIFACT_REASON };
  }

  // The server ran it and sealed it; the run is missing reference metadata. Calling that
  // client-asserted told a buyer the demo report was theirs, not the engine's.
  if (prov?.status === "server_executed_missing_references") {
    return {
      kind: "server_executed_reference_gap",
      label: "SERVER-EXECUTED, REFERENCES INCOMPLETE",
      reason: MISSING_REFERENCES_REASON,
    };
  }
  if (prov?.status === "unverified_legacy_params") {
    return { kind: "unsealed_server_run", label: "SERVER-EXECUTED, NOT SEALED", reason: LEGACY_PARAMS_REASON };
  }
  if (prov?.status === "unverified_legacy_result") {
    return { kind: "unsealed_server_run", label: "SERVER-EXECUTED, NOT SEALED", reason: LEGACY_RESULT_REASON };
  }
  if (prov?.status === "unverified_legacy_payload") {
    return { kind: "unsealed_server_run", label: "SERVER-EXECUTED, NOT SEALED", reason: LEGACY_PAYLOAD_REASON };
  }

  const isTampered = Boolean(prov?.tamper_detected) || (prov?.signature_valid === false && prov?.status === "verified");
  if (isTampered) {
    return {
      kind: "tampered",
      label: "TAMPER DETECTED / INVALID SIGNATURE",
      reason: "The payload retrieved from storage does not match the signature recorded at creation.",
    };
  }

  return {
    kind: "client_asserted",
    label: "CLIENT-ASSERTED UNVERIFIED DATA",
    reason: "These contents were supplied by the client that shared them, not produced by the engine.",
  };
}

/**
 * What the report prints where an input fingerprint would go.
 *
 * The SHA-256 of an empty object is a fingerprint of nothing. The trial seed wrote one into a
 * run's input_hash, and the report page printed it under "SHA-256 Input Lineage Fingerprint" on
 * a page whose argument is that every result carries a verifiable input hash. When there is no
 * input profile to hash, the page says so instead of showing a hash that describes nothing.
 */
export const NO_INPUT_LINEAGE =
  "NOT RECORDED (this run carries no input profile, so there is no input fingerprint to show)";

export function reportedInputLineage(hash?: string | null): string {
  return hash && hash.trim().length > 0 ? hash : NO_INPUT_LINEAGE;
}
