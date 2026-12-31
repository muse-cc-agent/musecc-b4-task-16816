#!/usr/bin/env python3
"""Semantic mutation testing against the reference implementation.

Each mutant is one targeted edit to the reference build (engine,
streaming pipeline, or a shared helper). A mutant is detected when
the fast behavior suite fails against it. Bench classes are excluded
for speed; every other behavior class plus the service tests run.
"""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _harness import ROOT, make_workspace, run_suite  # noqa: E402

ENGINE = "app/riskmig/engine.py"
STREAM = "app/riskmig/streaming.py"
SERIAL = "app/riskmig/serialization.py"
TIMEUTIL = "app/riskmig/timeutil.py"

MUTANTS = [
    ("band_low_edge", ENGINE, "if score < 30:", "if score < 31:"),
    ("band_medium_edge", ENGINE, "elif score < 60:", "elif score < 61:"),
    ("band_high_edge", ENGINE, "elif score < 85:", "elif score < 86:"),
    ("escalation_count", ENGINE, "if signal_count >= 3:",
     "if signal_count > 3:"),
    ("watchlist_floor", ENGINE, "idx = max(idx, 2)", "idx = max(idx, 1)"),
    ("three_exp_factor", ENGINE, "return amount_cents * 10",
     "return amount_cents * 100"),
    ("zero_exp_divisor", ENGINE, "Decimal(amount_cents) / Decimal(100)",
     "Decimal(amount_cents) / Decimal(10)"),
    ("half_even_rounding", ENGINE,
     "from decimal import ROUND_HALF_EVEN, Decimal",
     "from decimal import ROUND_HALF_UP as ROUND_HALF_EVEN, Decimal"),
    ("signals_order", ENGINE, "return sorted(out)",
     "return sorted(out, reverse=True)"),
    ("signal_aliases", ENGINE, "cleaned = canonical(token)",
     "cleaned = token.strip().upper().replace('-', '_')"),
    ("v2_score_readback", ENGINE,
     'int(round(float(record.get("risk_score", 0)) * 100))',
     'int(round(float(record.get("risk_score", 0)) * 10))'),
    ("minor_positive", ENGINE, "and convert_minor(cents, currency) <= 0:",
     "and convert_minor(cents, currency) < 0:"),
    ("score_range", ENGINE, "score < 0 or score > 100",
     "score < 0 or score > 101"),
    ("currency_len", ENGINE, "len(currency) != 3", "len(currency) != 2"),
    ("unknown_schema", ENGINE, "if schema not in (1, 2)",
     "if schema not in (1, 2, 3)"),
    ("missing_txn_code", ENGINE, 'raise Quarantine("missing_txn")',
     'raise Quarantine("bad_json")'),
    ("bad_ip_code", ENGINE, 'raise Quarantine("bad_ip", txn)',
     'raise Quarantine("bad_ts", txn)'),
    ("risk_score_scale", ENGINE, 'round(f["score"] / 100, 4)',
     'round(f["score"] / 1000, 4)'),
    ("idem_key_len", SERIAL, "hexdigest()[:32]", "hexdigest()[:16]"),
    ("iso_format", TIMEUTIL, '"%Y-%m-%dT%H:%M:%SZ"',
     '"%Y-%m-%dT%H:%M:00Z"'),
    ("tombstone_equal_ts", STREAM, "t.ts >= w.ts", "t.ts > w.ts"),
    ("dedupe_seq_tie", STREAM, "ORDER BY ts DESC, seq DESC",
     "ORDER BY ts DESC, seq ASC"),
    ("output_sort", STREAM, "ORDER BY w.occurred, w.txn",
     "ORDER BY w.txn, w.occurred"),
    ("deduped_count", STREAM, '"deduped": self.valid - distinct,',
     '"deduped": self.valid,'),
    ("tombstoned_count", STREAM, '"tombstoned": distinct - len(rows),',
     '"tombstoned": 0,'),
    ("quarantined_count", STREAM, '"quarantined": self.quarantined,',
     '"quarantined": 0,'),
    ("read_count", STREAM, '"read": self.read,', '"read": self.read + 1,'),
    ("emitted_count", STREAM, '"emitted": len(rows),',
     '"emitted": len(rows) + 1,'),
    ("winner_rank", STREAM, "WHERE w.rn = 1", "WHERE w.rn <= 2"),
    ("quarantine_order", STREAM, "ORDER BY seq\")", "ORDER BY seq DESC\")"),
    ("resume_flag", STREAM, 'summary["resumed"] = True',
     'summary["resumed"] = False'),
    ("batch_size_guard", STREAM, "if batch_size <= 0:",
     "if batch_size < 0:"),
    ("blank_line_skip", STREAM, "if line.strip():", "if True:"),
    ("resume_hash_gate", STREAM, "if resumable(checkpoint, input_path, output_path):",
     "if False and resumable(checkpoint, input_path, output_path):"),
]


def main():
    tmp, work = make_workspace(patch="solution/reference.patch")
    results = []
    try:
        originals = {}
        for _name, rel, _old, _new in MUTANTS:
            if rel not in originals:
                originals[rel] = (work / rel).read_text(encoding="utf-8")
        for name, rel, old, new in MUTANTS:
            original = originals[rel]
            if original.count(old) < 1:
                results.append({"mutant": name, "status": "not_applied"})
                print("%s NOT_APPLIED" % name)
                continue
            (work / rel).write_text(original.replace(old, new, 1),
                                    encoding="utf-8")
            res = run_suite(work, fast=True)
            detected = res["exit_code"] != 0
            results.append({"mutant": name, "detected": detected,
                            "exit_code": res["exit_code"],
                            "tests_ran": res["tests_ran"],
                            "elapsed_s": res["elapsed_s"]})
            print("%s detected=%s exit=%d" % (name, detected,
                                              res["exit_code"]))
            (work / rel).write_text(original, encoding="utf-8")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    detected = sum(1 for r in results if r.get("detected"))
    report = {"total": len(results), "detected": detected,
              "detection_rate": round(detected / len(results), 4)
              if results else 0,
              "suite": "fast behavior classes plus integrity and service, "
                       "bench excluded",
              "mutants": results}
    (ROOT / "audit/mutation_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    print("mutation detection rate %d/%d = %.1f%%" % (
        detected, len(results), 100 * report["detection_rate"]))
    return 0 if report["detection_rate"] >= 0.95 else 1


if __name__ == "__main__":
    sys.exit(main())
