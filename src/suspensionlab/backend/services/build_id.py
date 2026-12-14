"""Real build identity for reports and signed records.

Wave 67b: one resolver for the whole app. This module used to read a short environment chain
of its own and ignore the commit the image records at build time, so a report printed
"Build commit UNSET" while /health was already publishing that same commit for the same
process. It now delegates to build_identity.build_commit(): the image's own record first,
then the platform's commit variables, validated as a hex SHA.

When nothing recorded a build it still returns the literal "UNSET". It never invents a
release id (wave 52; replaces the old "BUILD-REL-2026.1" fallback).
"""
from suspensionlab.backend.services.build_identity import build_commit

UNSET = "UNSET"


def resolve_build_id() -> str:
    return build_commit() or UNSET
