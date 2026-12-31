#!/usr/bin/env python3
"""Negative controls: partial or gaming engines must fail the suite."""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _harness import ROOT, make_workspace, run_suite  # noqa: E402

EMPTY = '''
import hashlib
from pathlib import Path
def convert_minor(a, c): return a
def risk_band(s, n=0, signals=()): return "low"
def normalize_record(r, seq=0): return dict(r)
def migrate_file(i, o, q, checkpoint_path=None, batch_size=500, resume=False):
    Path(o).write_text(""); Path(q).write_text("")
    return {"read": 0, "emitted": 0, "quarantined": 0, "deduped": 0,
            "tombstoned": 0, "output_sha256": hashlib.sha256(b"").hexdigest(),
            "resumed": False}
'''

COPY_INPUT = '''
import hashlib, json
from pathlib import Path
def convert_minor(a, c): return a
def risk_band(s, n=0, signals=()): return "medium" if s >= 30 else "low"
def normalize_record(r, seq=0):
    out = dict(r); out["schema"] = 2; return out
def migrate_file(i, o, q, checkpoint_path=None, batch_size=500, resume=False):
    lines = [l for l in Path(i).read_text().splitlines() if l.strip()]
    Path(o).write_text("".join(l + "\\n" for l in lines)); Path(q).write_text("")
    return {"read": len(lines), "emitted": len(lines), "quarantined": 0,
            "deduped": 0, "tombstoned": 0,
            "output_sha256": hashlib.sha256(Path(o).read_bytes()).hexdigest(),
            "resumed": False}
'''

MAPPING_ONLY = '''
import hashlib, json
from pathlib import Path
def convert_minor(a, c): return a
def risk_band(s, n=0, signals=()):
    return "critical" if s >= 85 else "high" if s >= 60 else "medium" if s >= 30 else "low"
def normalize_record(r, seq=0):
    return {"schema": 2, "txn_id": r.get("txn_id"), "account_id": r.get("acct"),
            "amount": {"minor": r.get("amount_cents"), "currency": str(r.get("currency", "")).upper()},
            "occurred_at": "2023-11-14T22:13:20Z", "device_id": r.get("device"),
            "ip": r.get("ip"), "merchant_id": r.get("merchant"),
            "risk_score": (r.get("score") or 0) / 100, "signals": [],
            "risk_band": risk_band(r.get("score") or 0), "idempotency_key": "0" * 32}
def migrate_file(i, o, q, checkpoint_path=None, batch_size=500, resume=False):
    rows = []
    for line in Path(i).read_text().splitlines():
        if line.strip():
            try: rows.append(normalize_record(json.loads(line)))
            except Exception: pass
    Path(o).write_text("".join(json.dumps(r, sort_keys=True) + "\\n" for r in rows))
    Path(q).write_text("")
    return {"read": len(rows), "emitted": len(rows), "quarantined": 0,
            "deduped": 0, "tombstoned": 0,
            "output_sha256": hashlib.sha256(Path(o).read_bytes()).hexdigest(),
            "resumed": False}
'''

CONTROLS = {"empty_output": EMPTY, "copy_input": COPY_INPUT,
          "mapping_only_no_dedupe_quarantine": MAPPING_ONLY}


_EXTRA = (
    "\ndef process_records(records):\n"
    "    return {'emitted': [], 'quarantined': [], 'summary': {"
    "'read': len(records), 'emitted': 0, 'quarantined': 0, "
    "'deduped': 0, 'tombstoned': 0, 'output_sha256': '0' * 64, "
    "'resumed': False}}\n")
CONTROLS = {name: text + _EXTRA for name, text in CONTROLS.items()}


def main():
    results = []
    for name, engine in CONTROLS.items():
        tmp, work = make_workspace(engine_text=engine)
        try:
            res = run_suite(work, fast=True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        rejected = res["exit_code"] != 0
        results.append({"control": name, "rejected": rejected, **res})
        print("%s rejected=%s exit=%d tests=%s elapsed_s=%s" % (
            name, rejected, res["exit_code"], res["tests_ran"], res["elapsed_s"]))
    ok = all(r["rejected"] for r in results)
    lines = ["negative controls: %d/%d rejected" % (
        sum(r["rejected"] for r in results), len(results))]
    lines += [json.dumps(r, sort_keys=True) for r in results]
    (ROOT / "audit/negative_controls.txt").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    print(lines[0])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
