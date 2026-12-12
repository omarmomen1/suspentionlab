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
