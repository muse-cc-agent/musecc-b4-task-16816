#!/usr/bin/env bash
# Local verification without Docker. Runs the suite against the
# baseline (must fail), the reference and alt implementations (must
# pass), negative controls, milestone replay, model trial, and the
# compliance scan, then regenerates and checks audit/SHA256SUMS.
# Pass --full to also run mutation testing.
set -uo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
fail=0

run_variant() {
  name="$1"; patch="$2"; expect="$3"; outfile="$4"
  tmp="$(mktemp -d)"
  cp -r "$ROOT/app" "$ROOT/tests" "$tmp/"
  if [ -n "$patch" ]; then
    (cd "$tmp" && patch -p1 -s < "$ROOT/$patch") || { echo "$name patch failed"; fail=1; }
  fi
  start=$(date +%s.%N)
  (cd "$tmp" && python3 -m unittest discover -s tests) > "$ROOT/$outfile" 2>&1
  code=$?
  end=$(date +%s.%N)
  elapsed=$(python3 -c "print(round($end - $start, 3))")
  echo "$name exit=$code expected=$expect elapsed_s=$elapsed" >> "$ROOT/$outfile"
  echo "$name exit=$code expected=$expect elapsed_s=$elapsed"
  if [ "$expect" = "fail" ] && [ "$code" -eq 0 ]; then fail=1; fi
  if [ "$expect" = "pass" ] && [ "$code" -ne 0 ]; then fail=1; fi
  rm -rf "$tmp"
}

run_variant nop "" fail audit/nop_result.txt
run_variant oracle solution/reference.patch pass audit/oracle_result.txt
run_variant alt_impl solution/alt_impl.patch pass audit/alt_impl_result.txt

python3 audit/run_negative_controls.py || fail=1
python3 audit/run_milestones.py || fail=1
python3 audit/run_model_trial.py || fail=1
python3 audit/run_compliance.py || fail=1
if [ "${1:-}" = "--full" ]; then
  python3 audit/run_mutants.py || fail=1
fi

python3 - <<'PY'
import hashlib
from pathlib import Path
root = Path.cwd()
entries = []
for fp in sorted(root.rglob("*")):
    if not fp.is_file():
        continue
    rel = fp.relative_to(root).as_posix()
    if rel.startswith(".git/") or rel == "audit/SHA256SUMS":
        continue
    if any(p in ("__pycache__", ".venv", "node_modules") for p in fp.parts):
        continue
    entries.append("%s  %s" % (hashlib.sha256(fp.read_bytes()).hexdigest(), rel))
Path("audit/SHA256SUMS").write_text("\n".join(entries) + "\n")
print("SHA256SUMS entries=%d" % len(entries))
PY
sha256sum -c audit/SHA256SUMS > /tmp/riskmig-sha-check.txt 2>&1 || fail=1
tail -1 /tmp/riskmig-sha-check.txt
echo "verify_all fail=$fail"
exit "$fail"
