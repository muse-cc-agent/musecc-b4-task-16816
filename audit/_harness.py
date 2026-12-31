"""Shared helpers for audit scripts. Copies the repo to a temp dir,
optionally applies a patch or swaps the engine, runs the test suite."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAST_CLASSES = [
    "tests.test_migration.TestMapping",
    "tests.test_migration.TestQuarantine",
    "tests.test_migration.TestDedupeTombstone",
    "tests.test_migration.TestIdempotentCheckpoint",
    "tests.test_anti_cheat",
    "tests.test_service",
]


def make_workspace(patch=None, engine_text=None):
    tmp = Path(tempfile.mkdtemp(prefix="riskmig-audit-"))
    work = tmp / "repo"
    shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns(
        ".git", "__pycache__", "*.pyc"))
    if patch:
        proc = subprocess.run(["patch", "-p1", "-i", str(work / patch)],
                              cwd=work, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError("patch failed: " + proc.stdout + proc.stderr)
    if engine_text is not None:
        (work / "app/riskmig/engine.py").write_text(engine_text, encoding="utf-8")
    return tmp, work


def run_suite(work, fast=False):
    if fast:
        cmd = [sys.executable, "-m", "unittest", *FAST_CLASSES]
    else:
        cmd = [sys.executable, "-m", "unittest", "discover", "-s", "tests"]
    env = {k: v for k, v in os.environ.items()
           if k not in ("PGHOST", "REDIS_HOST", "REQUIRE_LIVE_INFRA",
                        "API_BASE_URL")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    start = time.perf_counter()
    proc = subprocess.run(cmd, cwd=work, capture_output=True, text=True,
                          timeout=300, env=env)
    elapsed = round(time.perf_counter() - start, 3)
    tail = (proc.stderr or proc.stdout).strip().splitlines()
    ran = None
    for line in tail:
        m = re.match(r"Ran (\d+) tests", line)
        if m:
            ran = int(m.group(1))
    return {"exit_code": proc.returncode, "elapsed_s": elapsed,
            "tests_ran": ran, "tail": tail[-4:] if tail else []}
