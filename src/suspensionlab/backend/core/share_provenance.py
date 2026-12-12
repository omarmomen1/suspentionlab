"""What a share can actually back, for every surface that reports it.

Kept in its own module with no imports beyond typing: every reader of a share derives the
reported provenance through this rule, and the solver-gate scanner walks imports, so a share
route must not reach physics-bearing code through a provenance helper.
"""
from __future__ import annotations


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
