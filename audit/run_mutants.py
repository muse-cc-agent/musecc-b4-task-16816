#!/usr/bin/env python3
"""Semantic mutation testing against the reference implementation.

Each mutant is one targeted edit to the reference engine. A mutant is
detected when the fast behavior suite fails against it. The bench tests
are excluded here for speed; every other behavior class runs.
"""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _harness import ROOT, make_workspace, run_suite  # noqa: E402

MUTANTS = [
    ("band_low_edge", "if score < 30:", "if score < 31:"),
    ("band_medium_edge", "elif score < 60:", "elif score < 61:"),
    ("band_high_edge", "elif score < 85:", "elif score < 86:"),
    ("escalation_count", "if signal_count >= 3:", "if signal_count > 3:"),
    ("watchlist_floor", "idx = max(idx, 2)", "idx = max(idx, 1)"),
    ("three_exp_factor", "return amount_cents * 10", "return amount_cents * 100"),
    ("zero_exp_divisor", "Decimal(amount_cents) / Decimal(100)",
     "Decimal(amount_cents) / Decimal(10)"),
    ("risk_score_scale", "round(score_int / 100, 4)", "round(score_int / 1000, 4)"),
    ("idem_key_len", "hexdigest()[:32]", "hexdigest()[:16]"),
    ("signals_order", "return sorted(out)", "return list(reversed(sorted(out)))"),
    ("tombstone_equal_ts", "WHERE t.txn IS NULL OR t.ts < c.ts",
     "WHERE t.txn IS NULL OR t.ts <= c.ts"),
    ("dedupe_seq_tie", "if row is None or (ts, seq) > (row[0], row[1]):",
     "if row is None or ts > row[0]:"),
    ("output_sort", "ORDER BY json_extract(c.body,'$.occurred_at'), c.txn",
     "ORDER BY c.txn"),
    ("deduped_count", '"deduped": valid - distinct,', '"deduped": valid,'),
    ("tombstoned_count", "tombstoned = distinct - len(rows)", "tombstoned = 0"),
    ("quarantined_count", '"quarantined": quarantined,', '"quarantined": 0,'),
    ("amount_positive", "if not _is_int(amount_cents) or amount_cents <= 0:",
     "if not _is_int(amount_cents) or amount_cents <= 1:"),
    ("minor_positive", "if minor <= 0:", "if minor < 0:"),
    ("score_range", "if not _is_int(score) or score < 0 or score > 100:",
     "if not _is_int(score) or score < 0 or score > 101:"),
    ("currency_len", "len(currency) != 3", "len(currency) != 2"),
    ("unknown_schema", "if schema not in (1, 2) or isinstance(schema, bool):",
     "if schema not in (1, 2, 3) or isinstance(schema, bool):"),
    ("missing_txn_code", 'raise Quarantine("missing_txn")',
     'raise Quarantine("bad_json")'),
    ("bad_ip_code", 'raise Quarantine("bad_ip", txn)',
     'raise Quarantine("bad_ts", txn)'),
    ("new_device_alias", '"device_new": "NEW_DEVICE",',
     '"device_new": "DEVICE_NEW",'),
    ("velocity_alias", '"velocity": "VELOCITY",', '"velocity": "VELOCITY_FLAG",'),
    ("iso_format", 'strftime("%Y-%m-%dT%H:%M:%SZ")',
     'strftime("%Y-%m-%dT%H:%M:00Z")'),
    ("resume_flag", 'summary["resumed"] = True', 'summary["resumed"] = False'),
    ("batch_size_guard", "if batch_size <= 0:", "if batch_size < 0:"),
    ("resume_hash_gate", 'if ckpt.get("completed") and ckpt.get("input_sha256") == input_hash',
     'if False and ckpt.get("completed") and ckpt.get("input_sha256") == input_hash'),
    ("blank_line_skip", "if not line.strip():", "if False and not line.strip():"),
    ("v2_score_readback", "int(round(score * 100))", "int(round(score * 10))"),
]


def main():
    tmp, work = make_workspace(patch="solution/reference.patch")
    results = []
    try:
        engine_path = work / "app/riskmig/engine.py"
        original = engine_path.read_text(encoding="utf-8")
        for name, old, new in MUTANTS:
            if original.count(old) < 1:
                results.append({"mutant": name, "status": "not_applied"})
                print("%s NOT_APPLIED" % name)
                continue
            engine_path.write_text(original.replace(old, new, 1), encoding="utf-8")
            res = run_suite(work, fast=True)
            detected = res["exit_code"] != 0
            results.append({"mutant": name, "detected": detected,
                            "exit_code": res["exit_code"],
                            "tests_ran": res["tests_ran"],
                            "elapsed_s": res["elapsed_s"]})
            print("%s detected=%s exit=%d" % (name, detected, res["exit_code"]))
        engine_path.write_text(original, encoding="utf-8")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    detected = sum(1 for r in results if r.get("detected"))
    report = {"total": len(results), "detected": detected,
              "detection_rate": round(detected / len(results), 4) if results else 0,
              "suite": "fast behavior classes plus integrity, bench excluded",
              "mutants": results}
    (ROOT / "audit/mutation_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("mutation detection rate %d/%d = %.1f%%" % (
        detected, len(results), 100 * report["detection_rate"]))
    return 0 if report["detection_rate"] >= 0.85 else 1


if __name__ == "__main__":
    sys.exit(main())
