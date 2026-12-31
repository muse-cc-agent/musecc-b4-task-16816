import json
import sys
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from riskmig.config import Settings  # noqa: E402
from riskmig.http_service import make_server  # noqa: E402
from riskmig.service import ServiceContext  # noqa: E402


def legacy(**over):
    rec = {"schema": 1, "txn_id": "SVC1", "acct": "A1",
           "amount_cents": 12350, "currency": "jpy", "ts": 1700000000,
           "device": "D1", "ip": "10.0.0.9", "merchant": "M1",
           "score": 10,
           "flags": "device_new,velocity,watchlist_merchant"}
    rec.update(over)
    return rec


class TestHttpServiceOffline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.context = ServiceContext(settings=Settings())
        cls.server = make_server("127.0.0.1", 0, cls.context)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                      daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            "http://127.0.0.1:%d%s" % (self.port, path), data=data,
            method=method, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode())

    def test_health_reports_backends(self):
        status, body = self.call("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "ok")
        self.assertTrue(body["db"]["ok"])
        self.assertTrue(body["cache"]["ok"])

    def test_migrate_endpoint_normalizes_and_persists(self):
        status, body = self.call("POST", "/migrate",
                                 {"records": [legacy()]})
        self.assertEqual(status, 200)
        self.assertEqual(body["summary"]["emitted"], 1)
        row = body["emitted"][0]
        self.assertEqual(row["amount"], {"minor": 124, "currency": "JPY"})
        self.assertEqual(row["signals"],
                         ["NEW_DEVICE", "VELOCITY", "WATCHLIST_MERCHANT"])
        self.assertEqual(row["risk_band"], "high")
        status, fetched = self.call("GET", "/records/SVC1")
        self.assertEqual(status, 200)
        self.assertEqual(fetched["txn_id"], "SVC1")
        self.assertEqual(fetched["risk_band"], "high")

    def test_records_pagination_and_summary(self):
        self.call("POST", "/migrate",
                  {"records": [legacy(txn_id="SVC2", ts=1700000100),
                               legacy(txn_id="SVC3", ts=1700000200)]})
        status, body = self.call("GET", "/records?limit=1&offset=0")
        self.assertEqual(status, 200)
        self.assertEqual(len(body["items"]), 1)
        self.assertEqual(body["total"], 2)
        self.assertTrue(body["has_more"])
        status, summary = self.call("GET", "/summary")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(summary["stored_events"], 2)


if __name__ == "__main__":
    unittest.main()
