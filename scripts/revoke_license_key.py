#!/usr/bin/env python3
"""Kill one self-issued licence key without reissuing everyone else's.

    python scripts/revoke_license_key.py --key SLPRO-PRO-...
    python scripts/revoke_license_key.py --key SLPRO-ENT-... --reason chargeback

The key is verified with the same signing secret the API uses, so the jti comes
out of a signed payload rather than an argument anyone can invent. The jti is
then written to every store the API consults: the in-memory registry, the
durable revoked_tokens table, and Redis when it is configured.

The key itself is never printed.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from suspensionlab.backend.security.jwt_utils import revoke_jti  # noqa: E402
from suspensionlab.backend.security.license_keys import (  # noqa: E402
    LicenseConfigError,
    LicenseExpiredError,
    LicenseInvalidError,
    verify_license_key,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Revoke one SLPRO- licence key by writing its jti to the revocation stores."
    )
    parser.add_argument("--key", required=True, help="The SLPRO-... key to revoke.")
    parser.add_argument(
        "--reason",
        default="license_revoked",
        help="Why it is being revoked (default: license_revoked).",
    )
    parser.add_argument("--secret", default=None, help="Optional signing secret override.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        verified = verify_license_key(args.key.strip(), secret_override=args.secret)
    except LicenseExpiredError:
        print("That key has already expired, so there is nothing left to revoke.")
        return 0
    except (LicenseInvalidError, LicenseConfigError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if not verified.jti:
        print("Error: this key carries no jti, so there is no handle to revoke.", file=sys.stderr)
        return 1

    asyncio.run(revoke_jti(verified.jti, verified.exp, args.reason))
    print(f"Revoked jti {verified.jti} ({verified.plan.value}). The key now refuses redemption.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
