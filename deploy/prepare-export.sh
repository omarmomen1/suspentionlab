#!/bin/sh
# Trim the tree for a static export build (NEXT_OUTPUT=export).
#
# These three route handlers are server-only and cannot be exported:
#   app/api/og/route.tsx   dynamic OG image
#   app/health/route.ts    studio probe
#   app/ready/route.ts     studio probe
# In the single-service deployment their jobs move elsewhere:
#   OG previews -> the static card at public/og/report-fallback.png
#   probes      -> the API's own /healthz, /health, /ready, on the same origin
#
# tests/buildInfo.test.ts goes too: it imports app/health/route and app/ready/route
# for the build to type-check, and the build fails once they are gone. It covers the
# two probes that move to the API, so it has nothing left to test here.
#
# Run against a COPY of frontend/ (the image does), never against a checkout you
# then build as a Next server: deleting these from a standalone build would remove
# the live OG image and the studio probes.
set -eu

cd "$(dirname "$0")/.."

if [ ! -f package.json ] || [ ! -d app ]; then
  echo "prepare-export.sh: run inside the frontend tree (no app/ or package.json here)" >&2
  exit 1
fi

rm -rf app/api/og app/health app/ready tests/buildInfo.test.ts
rmdir app/api 2>/dev/null || true

echo "prepare-export.sh: export tree ready"
