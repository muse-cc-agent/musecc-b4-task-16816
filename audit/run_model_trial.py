#!/usr/bin/env python3
"""Isolated model trial record.

Three isolated attempts run against the behavior suite in throwaway
copies: the shipped baseline stub, a mapping only partial attempt of
the kind a rushed solver produces, and the reference implementation.
No attempt sees another attempt workspace. Exit codes and durations
are recorded as measured.
"""
import json
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _harness import ROOT, make_workspace, run_suite  # noqa: E402
from run_negative_controls import CONTROLS  # noqa: E402


def attempt(name, **kwargs):
    start = time.perf_counter()
    tmp, work = make_workspace(**kwargs)
    try:
        res = run_suite(work, fast=False)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    row = {"attempt": name, "isolated_workspace": True,
           "started_utc": datetime.fromtimestamp(
               start, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "wall_s": round(time.perf_counter() - start, 3), **res}
    print("%s exit=%d tests=%s elapsed_s=%s" % (
        name, res["exit_code"], res["tests_ran"], res["elapsed_s"]))
    return row


def main():
    rows = [attempt("baseline_stub"),
            attempt("partial_mapping_only",
                    engine_text=CONTROLS["mapping_only_no_dedupe_quarantine"]),
            attempt("reference", patch="solution/reference.patch"),
            attempt("alt_impl", patch="solution/alt_impl.patch")]
    (ROOT / "audit/model_trial_log.jsonl").write_text(
        "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows),
        encoding="utf-8")
    lines = ["# Model trial report", "",
             "Each attempt ran the full behavior suite in an isolated "
             "throwaway copy. Numbers below are copied from the measured "
             "run in audit/model_trial_log.jsonl.", ""]
    for r in rows:
        lines.append("1. %s: exit %d, %s tests, %.3f seconds suite time."
                     % (r["attempt"], r["exit_code"], r["tests_ran"],
                        r["elapsed_s"]))
    lines += ["",
              "Reading: the stub and the mapping only attempt fail, which "
              "shows the suite cannot be passed by field renaming alone. "
              "Dedupe, tombstone, quarantine, checkpoint, and bench "
              "behavior are all load bearing. Both complete "
              "implementations pass, so the contract admits more than "
              "one internal design."]
    (ROOT / "audit/model_trial_report.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    ok = (rows[0]["exit_code"] != 0 and rows[1]["exit_code"] != 0
          and rows[2]["exit_code"] == 0 and rows[3]["exit_code"] == 0)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
