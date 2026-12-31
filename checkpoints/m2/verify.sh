#!/bin/sh
# Milestone m2 checkpoint replay. Runs the migration over the fixture
# input and compares the summary and emitted rows with expected.json.
set -u
export PYTHONDONTWRITEBYTECODE=1
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(CDPATH= cd -- "$HERE/../.." && pwd)
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT INT TERM
PYTHONPATH="$ROOT/app" python3 -B -m riskmig migrate \
  --input "$HERE/input.ndjson" --output "$TMP/out.ndjson" \
  --quarantine "$TMP/q.ndjson" --checkpoint "$TMP/c.json" \
  > "$TMP/summary.json" 2> "$TMP/stderr.txt"
code=$?
if [ "$code" -ne 0 ]; then
  cat "$TMP/stderr.txt"
  echo "checkpoint m2 migrate failed exit=$code"
  exit 1
fi
python3 -B - "$HERE/expected.json" "$TMP/summary.json" "$TMP/out.ndjson" <<'PYEOF' > "$TMP/check.txt" 2>&1
import json
import sys
expected = json.load(open(sys.argv[1]))
summary = json.load(open(sys.argv[2]))
rows = [json.loads(line) for line in open(sys.argv[3]) if line.strip()]
checks = {}
for key in ("emitted", "quarantined", "deduped", "tombstoned"):
    if key in expected:
        checks[key] = summary[key] == expected[key]
if "txn_order" in expected:
    checks["txn_order"] = [r["txn_id"] for r in rows] == expected["txn_order"]
if "minors" in expected:
    checks["minors"] = [r["amount"]["minor"] for r in rows] == expected["minors"]
if "bands" in expected:
    checks["bands"] = [r["risk_band"] for r in rows] == expected["bands"]
print(json.dumps({"milestone": "m2", "checks": checks}, sort_keys=True))
sys.exit(0 if all(checks.values()) else 1)
PYEOF
code=$?
cat "$TMP/check.txt"
if [ "$code" -ne 0 ]; then
  echo "checkpoint m2 FAILED"
  exit 1
fi
echo "checkpoint m2 ok"
exit 0
