import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from riskmig import convert_minor, generate_records, migrate_file, normalize_record, risk_band  # noqa: E402


def legacy(**over):
    rec = {"schema": 1, "txn_id": "T1", "acct": "A1", "amount_cents": 12345,
           "currency": "usd", "ts": 1700000000, "device": "D1",
           "ip": "10.0.0.9", "merchant": "M1", "score": 73,
           "flags": "velocity,geo_mismatch"}
    rec.update(over)
    return rec


class MigrationCase(unittest.TestCase):
    def run_mig(self, lines, **kw):
        tmp = tempfile.mkdtemp()
        src = Path(tmp) / "in.ndjson"
        src.write_text("".join(
            (l if isinstance(l, str) else json.dumps(l)) + "\n" for l in lines))
        out, quar, ckpt = (Path(tmp) / n for n in ("out.ndjson", "q.ndjson", "c.json"))
        summary = migrate_file(str(src), str(out), str(quar),
                               checkpoint_path=str(ckpt), **kw)
        emitted = [json.loads(l) for l in out.read_text().splitlines() if l]
        quarantined = [json.loads(l) for l in quar.read_text().splitlines() if l]
        return summary, emitted, quarantined, (src, out, quar, ckpt)


class TestMapping(MigrationCase):
    def test_v1_fields_normalized(self):
        _, out, quar, _ = self.run_mig([legacy()])
        self.assertEqual(quar, [])
        row = out[0]
        self.assertEqual(row["schema"], 2)
        self.assertEqual(row["account_id"], "A1")
        self.assertEqual(row["amount"], {"minor": 12345, "currency": "USD"})
        self.assertEqual(row["occurred_at"], "2023-11-14T22:13:20Z")
        self.assertEqual(row["risk_score"], 0.73)
        self.assertEqual(row["signals"], ["GEO_MISMATCH", "VELOCITY"])
        self.assertEqual(row["risk_band"], "high")
        self.assertEqual(row["device_id"], "D1")
        self.assertEqual(row["merchant_id"], "M1")

    def test_idempotency_key_formula(self):
        row = normalize_record(legacy())
        expect = hashlib.sha256(
            b"T1|A1|12345|USD|2023-11-14T22:13:20Z").hexdigest()[:32]
        self.assertEqual(row["idempotency_key"], expect)

    def test_currency_exponents(self):
        self.assertEqual(convert_minor(12345, "USD"), 12345)
        self.assertEqual(convert_minor(12350, "JPY"), 124)
        self.assertEqual(convert_minor(12250, "JPY"), 122)
        self.assertEqual(convert_minor(12345, "KWD"), 123450)
        _, out, _, _ = self.run_mig([legacy(currency="jpy", amount_cents=10049)])
        self.assertEqual(out[0]["amount"], {"minor": 100, "currency": "JPY"})

    def test_band_thresholds_and_escalation(self):
        self.assertEqual(risk_band(0), "low")
        self.assertEqual(risk_band(29), "low")
        self.assertEqual(risk_band(30), "medium")
        self.assertEqual(risk_band(59), "medium")
        self.assertEqual(risk_band(60), "high")
        self.assertEqual(risk_band(84), "high")
        self.assertEqual(risk_band(85), "critical")
        self.assertEqual(risk_band(100), "critical")
        self.assertEqual(risk_band(10, 3), "medium")
        self.assertEqual(risk_band(95, 4), "critical")
        self.assertEqual(risk_band(5, 1, ["SANCTIONED_MERCHANT"]), "high")

    def test_signal_aliases_unknown_and_dedupe(self):
        row = normalize_record(legacy(
            flags="device_new,NEW-DEVICE,velocity,velocity,odd signal,,"))
        self.assertEqual(row["signals"], ["NEW_DEVICE", "ODD_SIGNAL", "VELOCITY"])

    def test_optional_fields_become_null(self):
        rec = legacy()
        for k in ("device", "ip", "merchant"):
            del rec[k]
        row = normalize_record(rec)
        self.assertIsNone(row["device_id"])
        self.assertIsNone(row["ip"])
        self.assertIsNone(row["merchant_id"])

    def test_missing_schema_treated_as_v1(self):
        rec = legacy()
        del rec["schema"]
        self.assertEqual(normalize_record(rec)["schema"], 2)


class TestQuarantine(MigrationCase):
    def test_reason_codes_and_order(self):
        lines = ["{not json", legacy(txn_id=""), legacy(txn_id="T2", schema=9),
                 legacy(txn_id="T3", amount_cents=0),
                 legacy(txn_id="T4", amount_cents=True),
                 legacy(txn_id="T5", currency="US"),
                 legacy(txn_id="T6", ts=100),
                 legacy(txn_id="T7", score=101),
                 legacy(txn_id="T8", acct=""),
                 legacy(txn_id="T9", ip="999.1.1.1"),
                 legacy(txn_id="TOK")]
        summary, out, quar, _ = self.run_mig(lines)
        self.assertEqual([q["reason"] for q in quar],
                         ["bad_json", "missing_txn", "unknown_schema",
                          "bad_amount", "bad_amount", "bad_currency",
                          "bad_ts", "bad_score", "bad_account", "bad_ip"])
        self.assertEqual([q["seq"] for q in quar], list(range(10)))
        self.assertIsNone(quar[0]["txn_id"])
        self.assertEqual(quar[3]["txn_id"], "T3")
        self.assertEqual(summary["quarantined"], 10)
        self.assertEqual(summary["emitted"], 1)
        self.assertEqual(out[0]["txn_id"], "TOK")

    def test_validation_priority_amount_before_currency(self):
        _, _, quar, _ = self.run_mig([legacy(amount_cents=-1, currency="X")])
        self.assertEqual(quar[0]["reason"], "bad_amount")

    def test_blank_lines_skipped(self):
        summary, out, _, _ = self.run_mig(["", legacy(), "   "])
        self.assertEqual(summary["read"], 1)
        self.assertEqual(len(out), 1)

    def test_empty_input(self):
        summary, out, quar, paths = self.run_mig([])
        self.assertEqual(summary["emitted"], 0)
        self.assertEqual(out, [])
        self.assertEqual(quar, [])
        self.assertEqual(summary["output_sha256"],
                         hashlib.sha256(b"").hexdigest())


class TestDedupeTombstone(MigrationCase):
    def test_latest_ts_wins_then_seq(self):
        lines = [legacy(amount_cents=100, ts=1700000100),
                 legacy(amount_cents=200, ts=1700000000),
                 legacy(amount_cents=300, ts=1700000100)]
        summary, out, _, _ = self.run_mig(lines)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["amount"]["minor"], 300)
        self.assertEqual(summary["deduped"], 2)

    def test_tombstone_newer_removes_older_ignored(self):
        lines = [legacy(txn_id="TA", ts=1700000000),
                 {"schema": 1, "txn_id": "TA", "deleted": True, "ts": 1700000500},
                 legacy(txn_id="TB", ts=1700000900),
                 {"schema": 1, "txn_id": "TB", "deleted": True, "ts": 1700000500},
                 legacy(txn_id="TC", ts=1700000000),
                 {"schema": 1, "txn_id": "TC", "deleted": True, "ts": 1700000000}]
        summary, out, _, _ = self.run_mig(lines)
        self.assertEqual([r["txn_id"] for r in out], ["TB"])
        self.assertEqual(summary["tombstoned"], 2)

    def test_bad_tombstone_quarantined(self):
        _, _, quar, _ = self.run_mig(
            [{"schema": 1, "txn_id": "TX", "deleted": True, "ts": 5}])
        self.assertEqual(quar[0]["reason"], "bad_ts")

    def test_output_sorted_by_time_then_txn(self):
        lines = [legacy(txn_id="T9", ts=1700000200),
                 legacy(txn_id="T2", ts=1700000100),
                 legacy(txn_id="T1", ts=1700000100)]
        _, out, _, _ = self.run_mig(lines)
        self.assertEqual([r["txn_id"] for r in out], ["T1", "T2", "T9"])

    def test_order_independent_checksum(self):
        lines = [legacy(txn_id="T%d" % i, ts=1700000000 + i * 7,
                        amount_cents=100 + i) for i in range(30)]
        s1, _, _, _ = self.run_mig(lines)
        s2, _, _, _ = self.run_mig(list(reversed(lines)))
        self.assertEqual(s1["output_sha256"], s2["output_sha256"])

    def test_sort_is_time_first_not_txn_first(self):
        lines = [legacy(txn_id="TA", ts=1700000900),
                 legacy(txn_id="TZ", ts=1700000100)]
        _, out, _, _ = self.run_mig(lines)
        self.assertEqual([r["txn_id"] for r in out], ["TZ", "TA"])

    def test_schema_three_is_unknown(self):
        _, _, quar, _ = self.run_mig([legacy(schema=3)])
        self.assertEqual(quar[0]["reason"], "unknown_schema")

    def test_sub_unit_zero_exponent_amount_quarantined(self):
        _, out, quar, _ = self.run_mig(
            [legacy(currency="JPY", amount_cents=49)])
        self.assertEqual(out, [])
        self.assertEqual(quar[0]["reason"], "bad_amount")

    def test_amount_of_one_cent_is_valid(self):
        _, out, quar, _ = self.run_mig([legacy(amount_cents=1)])
        self.assertEqual(quar, [])
        self.assertEqual(out[0]["amount"]["minor"], 1)


class TestIdempotentCheckpoint(MigrationCase):
    def test_v2_input_rerun_is_byte_identical(self):
        lines = [legacy(txn_id="T%d" % i, ts=1700000000 + i,
                        score=i % 101) for i in range(12)]
        _, _, _, paths = self.run_mig(lines)
        src, out, quar, _ = paths
        out2 = Path(str(out) + ".2")
        q2 = Path(str(quar) + ".2")
        s2 = migrate_file(str(out), str(out2), str(q2))
        self.assertEqual(out.read_bytes(), out2.read_bytes())
        self.assertEqual(s2["quarantined"], 0)
        self.assertEqual(s2["emitted"], 12)

    def test_resume_completed_checkpoint(self):
        summary, _, _, paths = self.run_mig([legacy()], batch_size=1)
        src, out, quar, ckpt = paths
        again = migrate_file(str(src), str(out), str(quar),
                             checkpoint_path=str(ckpt), resume=True)
        self.assertTrue(again["resumed"])
        self.assertEqual(again["output_sha256"], summary["output_sha256"])
        self.assertEqual(again["emitted"], 1)

    def test_resume_incomplete_checkpoint_reprocesses_clean(self):
        summary, out, _, paths = self.run_mig(
            [legacy(txn_id="TA"), legacy(txn_id="TB", ts=1700000100)])
        src, outp, quar, ckpt = paths
        ckpt.write_text(json.dumps({"completed": False, "processed": 1}))
        outp.write_text('{"partial":true}\n')
        again = migrate_file(str(src), str(outp), str(quar),
                             checkpoint_path=str(ckpt), resume=True)
        self.assertFalse(again["resumed"])
        self.assertEqual(again["emitted"], 2)
        self.assertEqual(again["output_sha256"], summary["output_sha256"])

    def test_checkpoint_contents(self):
        summary, _, _, paths = self.run_mig([legacy()])
        ckpt = json.loads(paths[3].read_text())
        self.assertTrue(ckpt["completed"])
        self.assertEqual(ckpt["processed"], 1)
        self.assertEqual(ckpt["output_sha256"], summary["output_sha256"])
        self.assertEqual(len(ckpt["input_sha256"]), 64)

    def test_batch_size_must_be_positive(self):
        with self.assertRaises(ValueError):
            self.run_mig([legacy()], batch_size=0)

    def test_small_batch_same_result(self):
        lines = generate_records(300, seed=7)
        s1, _, _, _ = self.run_mig(lines, batch_size=500)
        s2, _, _, _ = self.run_mig(lines, batch_size=3)
        self.assertEqual(s1["output_sha256"], s2["output_sha256"])
        self.assertEqual(s1["emitted"], s2["emitted"])


class TestCliAndPerf(MigrationCase):
    def cli(self, *args):
        env = dict(os.environ, PYTHONPATH=str(ROOT / "app"))
        proc = subprocess.run([sys.executable, "-m", "riskmig", *args],
                              capture_output=True, text=True, env=env, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout.strip().splitlines()[-1])

    def test_cli_migrate(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "in.ndjson"
            src.write_text(json.dumps(legacy()) + "\n")
            report = self.cli("migrate", "--input", str(src),
                              "--output", str(Path(tmp) / "o"),
                              "--quarantine", str(Path(tmp) / "q"))
            self.assertEqual(report["emitted"], 1)
            self.assertFalse(report["resumed"])

    def test_bench_deterministic_counts_and_bound(self):
        start = time.perf_counter()
        r1 = self.cli("bench", "--records", "20000", "--seed", "16816",
                      "--batch-size", "500")
        wall = time.perf_counter() - start
        r2 = self.cli("bench", "--records", "20000", "--seed", "16816",
                      "--batch-size", "500")
        self.assertEqual(r1["output_sha256"], r2["output_sha256"])
        self.assertEqual(r1["emitted"], r2["emitted"])
        self.assertGreater(r1["records"], 20000)
        self.assertGreater(r1["records_per_sec"], 0)
        self.assertGreater(r1["peak_rss_kb"], 0)
        self.assertLess(wall, 20)

    def test_synthetic_seed_deterministic(self):
        self.assertEqual(generate_records(50, seed=42),
                         generate_records(50, seed=42))
        self.assertNotEqual(generate_records(50, seed=42),
                            generate_records(50, seed=43))


if __name__ == "__main__":
    unittest.main()
