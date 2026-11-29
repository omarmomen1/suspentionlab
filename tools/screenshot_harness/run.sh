#!/bin/bash
# usage: run.sh <url-path> <out.png> steps...
cd /tmp/harness; python3 mock_api.py > mock.log 2>&1 & M=$!
cd /tmp/sl/frontend; NODE_OPTIONS=--max-old-space-size=1300 npx next dev -p 3100 > /tmp/harness/next.log 2>&1 & N=$!
curl -s -o /dev/null -m 100 localhost:3100$1
P=$1; O=$2; shift 2
python3 /tmp/harness/shot.py "http://localhost:3100$P" "$O" "$@"
kill $M $N 2>/dev/null; pkill -f "next dev" 2>/dev/null; wait 2>/dev/null
