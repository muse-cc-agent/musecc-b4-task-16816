#!/usr/bin/env python3
"""Replay M1 to M4 checkpoint fixtures against the reference build."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _harness import ROOT, make_workspace  # noqa: E402


def migrate(work, src, tmp, extra=()):
    env = dict(os.environ, PYTHONPATH=str(work / "app"))
    out, quar, ckpt = tmp / "out.ndjson", tmp / "q.ndjson", tmp / "c.json"
    proc = subprocess.run(
        [sys.executable, "-m", "riskmig", "migrate", "--input", str(src),
         "--output", str(out), "--quarantine", str(quar),
         "--checkpoint", str(ckpt), *extra],
        capture_output=True, text=True, env=env, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr)
    rows = [json.loads(l) for l in out.read_text().splitlines() if l]
    return json.loads(proc.stdout), rows, out, quar, ckpt


def main():
    tmp_root, work = make_workspace(patch="solution/reference.patch")
    results = []
    try:
        for mid in ("m1", "m2", "m3", "m4"):
            start = time.perf_counter()
            expected = json.loads(
                (work / "checkpoints" / mid / "expected.json").read_text())
            with tempfile.TemporaryDirectory() as td:
                tmp = Path(td)
                summary, rows, out, quar, ckpt = migrate(
                    work, work / "checkpoints" / mid / "input.ndjson", tmp)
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
                if expected.get("rerun_byte_identical"):
                    first = out.read_bytes()
                    s2, _, out2, _, _ = migrate(work, out, tmp / "second"
                                                if (tmp / "second").mkdir() is None else tmp)
                    checks["rerun_byte_identical"] = out2.read_bytes() == first
                if expected.get("resume_flag"):
                    env = dict(os.environ, PYTHONPATH=str(work / "app"))
                    proc = subprocess.run(
                        [sys.executable, "-m", "riskmig", "migrate",
                         "--input", str(work / "checkpoints" / mid / "input.ndjson"),
                         "--output", str(out), "--quarantine", str(quar),
                         "--checkpoint", str(ckpt), "--resume"],
                        capture_output=True, text=True, env=env, timeout=120)
                    checks["resume_flag"] = json.loads(proc.stdout)["resumed"] is True
            ok = all(checks.values())
            results.append({"milestone": mid.upper(), "passed": ok,
                            "checks": checks, "summary": summary,
                            "elapsed_s": round(time.perf_counter() - start, 3)})
            print("%s passed=%s checks=%s" % (mid.upper(), ok, checks))
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)
    report = {"milestones": results,
              "all_passed": all(r["passed"] for r in results)}
    (ROOT / "audit/milestones_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
