#!/usr/bin/env bash
# Run one conf against a locally built Certora Prover jar.
# Usage: scripts/run_local.sh <conf> <emv.jar> <workdir>
# Needs: CERTORA pointing at the local build output (see README), z3 and cvc5 on PATH.
set -euo pipefail
conf=$(realpath "$1"); jar=$(realpath "$2"); work="$3"
repo=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$work"
cp -r "$repo/src" "$repo/certora" "$work/"
ln -sfn "$repo/node_modules" "$work/node_modules"
python3 - "$conf" "$work/run.conf" <<'PY'
import json, sys
c = json.load(open(sys.argv[1]))
for k in ("server", "wait_for_results", "msg"):
    c.pop(k, None)
json.dump(c, open(sys.argv[2], "w"), indent=2)
PY
cd "$work"
export PATH="$CERTORA:$PATH"
# The AWS SDK inside the prover cannot parse IPv6 entries in NO_PROXY; the local run needs no network.
env -u NO_PROXY -u no_proxy python3 "$CERTORA/certoraRun.py" run.conf --jar "$jar"
