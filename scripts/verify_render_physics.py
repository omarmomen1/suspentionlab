#!/usr/bin/env python3
"""Read the deploy-time proof through the live API. Standard library only."""
import argparse
import json
import sys
import urllib.error
import urllib.request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url", help="API origin, for example https://suspensionlab-api-docker.onrender.com")
    parser.add_argument("--timeout", type=float, default=30)
    args = parser.parse_args()
    try:
        try:
            response = urllib.request.urlopen(args.base_url.rstrip("/") + "/health/physics", timeout=args.timeout)
        except urllib.error.HTTPError as exc:
            response = exc
        with response:
            report = json.load(response)
            code = response.status
        print(json.dumps(report, indent=2, allow_nan=False))
        checks = report.get("checks", [])
        return 0 if code == 200 and report.get("status") == "pass" and len(checks) >= 12 and all(
            c.get("passed") is True for c in checks
        ) else 1
    except Exception as exc:
        print(f"PHYSICS_DEPLOY_CHECK_FAILED: {type(exc).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
