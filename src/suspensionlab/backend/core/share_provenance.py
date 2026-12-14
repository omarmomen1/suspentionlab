"""What a share can actually back, for every surface that reports it.

Kept in its own module with no imports beyond typing: every reader of a share derives the
reported provenance through this rule, and the solver-gate scanner walks imports, so a share
route must not reach physics-bearing code through a provenance helper.
"""
from __future__ import annotations

import hashlib


# Labels that claim the server executed the run. A stored label is a claim about who ran it, not
# about what was sealed over it, so each of these still has to earn the seal below.
SERVER_EXECUTED_STATES = ("verified", "server_executed_missing_references")


def reported_share_provenance(stored_provenance, artifact_hash) -> str:
    """The provenance a share may report, given what is stored against it.

    A share with no artifact hash cannot be hash-sealed, whatever its stored provenance says.
    Rows written before this rule existed still carry "verified" in the column, so every reader
    derives the reported value from the row rather than echoing the label. One rule, one place.

    This is separate from whether a stored HMAC verifies: signature_valid answers "does the
    signature match the hashes it covers", which is a different question from "is there a seal
    over an artifact".
    """
    if stored_provenance in SERVER_EXECUTED_STATES and not artifact_hash:
        return "unverified_no_artifact"
    return stored_provenance


# The SHA-256 of the canonical empty object. A fingerprint taken over nothing is the fingerprint
# of nothing, and one was printed on the report page as a run's input lineage. Computed with the
# stdlib here rather than imported, because this module is on the share routes' import path and
# the solver-gate scanner walks imports: a share route must not reach physics-bearing code. The
# equality with canonical_hash({}) is asserted in tests, so the two cannot drift apart silently.
EMPTY_INPUT_HASH = hashlib.sha256(b"{}").hexdigest()


def reported_input_hash(value):
    """The input-lineage fingerprint a run may show, or None when there is none to show.

    The trial seed wrote the empty-object hash into input_hash for a run that carries no input
    profile. Recognising the value is enough: no stored row is rewritten and no seal is recomputed.
    """
    if not value or value == EMPTY_INPUT_HASH:
        return None
    return value
# Every state a share can report. The stored ones are what the writers put in the column; the
# derived ones are what a reader may report about a row (no artifact to seal, or a record written
# before the hash covered its own payload).
STORED_SHARE_PROVENANCE_STATES = (
    "verified",
    "client-asserted",
    "server_executed_missing_references",
)
DERIVED_SHARE_PROVENANCE_STATES = (
    "unverified_no_artifact",
    "unverified_legacy_params",
    "unverified_legacy_result",
    "unverified_legacy_payload",
)
SHARE_PROVENANCE_STATES = STORED_SHARE_PROVENANCE_STATES + DERIVED_SHARE_PROVENANCE_STATES


# One sentence per state, in one place. Two routes tell a caller about the share they just made,
# and a second copy of this decision is how one of them came to tell a customer that a share
# carrying a canonical artifact hash had "no artifact hash on record": its copy branched on
# "verified" and sent every other state, including the server-executed reference-gap state, to the
# no-seal sentence. Each sentence below says only what its own state establishes.
SHARE_MESSAGES = {
    "verified": "Report shared with hash-sealed engine provenance.",
    "unverified_no_artifact": (
        "Report shared from a run this server executed, but without a hash seal: no "
        "artifact hash is on record for it, so the file's integrity is not provable from "
        "this link. The contents are not client-supplied."
    ),
    "unverified_legacy_params": (
        "Report shared from a run this server executed, but this record predates the report "
        "hash covering its own parameters. Its parameters cannot be checked against it, so "
        "the link carries no provable seal. Nothing here says the contents changed."
    ),
    "unverified_legacy_result": (
        "Report shared from a run this server executed, but this record predates the report "
        "hash covering its own results. Its results cannot be checked against it, so the "
        "link carries no provable seal. Nothing here says the contents changed."
    ),
    "unverified_legacy_payload": (
        "Report shared from a run this server executed, but this record predates the report "
        "hash covering its own parameters and results. Neither can be checked against it, so "
        "the link carries no provable seal. Nothing here says the contents changed."
    ),
    "server_executed_missing_references": (
        "Report shared from a run this server executed. Some reference metadata is not set on "
        "the run (a tyre or telemetry reference, for example), so the report cannot be tied to "
        "a specific dataset. The contents are not client-supplied."
    ),
    "client-asserted": (
        "Report shared. Note: contents were supplied by the client and are labelled "
        "'client-asserted' — they are NOT verified engine output."
    ),
}


# Said when a state reaches this module that the map above does not know. It claims nothing about
# a seal or about who supplied the contents, because nothing here has established either.
UNRECOGNISED_STATE_MESSAGE = (
    "Report shared. This build does not recognise the provenance recorded against this report, so "
    "it makes no claim here about what was sealed or who supplied the contents."
)


def share_message(provenance: str) -> str:
    """The sentence the caller is told about the share they just made.

    Every state in SHARE_PROVENANCE_STATES has its own sentence; a state this build does not
    recognise gets the neutral one rather than a claim it cannot support.
    """
    return SHARE_MESSAGES.get(provenance, UNRECOGNISED_STATE_MESSAGE)
