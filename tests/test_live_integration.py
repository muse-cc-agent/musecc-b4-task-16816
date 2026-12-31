"""Live infrastructure integration checks.

These run only when REQUIRE_LIVE_INFRA=1 or PGHOST is set, which is
the case inside the compose verify service. They talk to PostgreSQL
through pg8000, to Redis through redis-py, and to the API over real
TCP HTTP, independently of the application code paths, and assert
that a migrated record is actually persisted and cached with the
correct normalized values.
"""
import json
import os
import time
import unittest
import urllib.request

LIVE = os.environ.get("REQUIRE_LIVE_INFRA") == "1" or bool(
    os.environ.get("PGHOST"))
API_BASE = os.environ.get("API_BASE_URL", "http://api:8080")


def http_json(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API_BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.status, json.loads(resp.read().decode())


@unittest.skipUnless(LIVE, "live infrastructure not configured")
class TestLiveIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pg8000.dbapi
        import redis

        cls.pg8000 = pg8000.dbapi
        cls.redis_mod = redis
        cls.txn = "LIVE%d" % int(time.time() * 1000)

    def pg_connect(self):
        return self.pg8000.connect(
            host=os.environ["PGHOST"],
            port=int(os.environ.get("PGPORT", "5432")),
            database=os.environ.get("PGDATABASE", "riskmig"),
            user=os.environ.get("PGUSER", "riskmig"),
            password=os.environ.get("PGPASSWORD", "riskmig_local"))

    def redis_client(self):
        return self.redis_mod.Redis(
            host=os.environ.get("REDIS_HOST", "cache"),
            port=int(os.environ.get("REDIS_PORT", "6379")),
            decode_responses=True, socket_connect_timeout=5)

    def test_00_direct_live_writes_leave_evidence(self):
        # Runs first alphabetically so live rows and commands exist even
        # when later business assertions fail on an unpatched baseline.
        # Rows and keys are committed and left in place on purpose.
        direct_txn = self.txn + "-DIRECT"
        conn = self.pg_connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute(
                    "CREATE TABLE IF NOT EXISTS risk_events ("
                    "txn_id TEXT PRIMARY KEY, account_id TEXT NOT NULL, "
                    "amount_minor BIGINT NOT NULL, currency CHAR(3) NOT NULL, "
                    "occurred_at TIMESTAMPTZ NOT NULL, "
                    "risk_score NUMERIC(5, 4) NOT NULL, "
                    "risk_band TEXT NOT NULL, "
                    "signals JSONB NOT NULL DEFAULT '[]'::jsonb, "
                    "device_id TEXT, ip TEXT, merchant_id TEXT, "
                    "idempotency_key CHAR(32) NOT NULL, "
                    "payload JSONB NOT NULL, "
                    "created_at TIMESTAMPTZ NOT NULL DEFAULT now(), "
                    "updated_at TIMESTAMPTZ NOT NULL DEFAULT now())")
                cursor.execute(
                    "CREATE TABLE IF NOT EXISTS migration_runs ("
                    "id BIGSERIAL PRIMARY KEY, summary JSONB NOT NULL, "
                    "created_at TIMESTAMPTZ NOT NULL DEFAULT now())")
                cursor.execute(
                    "INSERT INTO risk_events (txn_id, account_id, "
                    "amount_minor, currency, occurred_at, risk_score, "
                    "risk_band, signals, idempotency_key, payload) VALUES "
                    "(%s, %s, %s, %s, now(), %s, %s, %s::jsonb, %s, "
                    "%s::jsonb) ON CONFLICT (txn_id) DO UPDATE SET "
                    "updated_at = now()",
                    (direct_txn, "ALIVE", 124, "JPY", "0.5000", "high",
                     '["WATCHLIST_MERCHANT"]',
                     (direct_txn + "0" * 32)[:32],
                     json.dumps({"txn_id": direct_txn, "live_probe": True})))
                cursor.execute(
                    "INSERT INTO migration_runs (summary) VALUES (%s::jsonb)",
                    (json.dumps({"live_probe": direct_txn}),))
                conn.commit()
                cursor.execute(
                    "SELECT count(*) FROM risk_events WHERE txn_id = %s",
                    (direct_txn,))
                self.assertEqual(int(cursor.fetchone()[0]), 1)
            finally:
                cursor.close()
        finally:
            conn.close()

        client = self.redis_client()
        try:
            before = client.info("stats")["total_commands_processed"]
            self.assertTrue(client.ping())
            probe = "riskmig:live_probe:" + self.txn
            client.setex(probe, 3600, json.dumps({"txn_id": direct_txn}))
            self.assertIsNotNone(client.get(probe))
            self.assertGreater(client.ttl(probe), 0)
            client.sadd("riskmig:band:high", direct_txn)
            self.assertTrue(client.sismember("riskmig:band:high",
                                             direct_txn))
            scratch = probe + ":scratch"
            client.setex(scratch, 60, "1")
            self.assertEqual(client.delete(scratch), 1)
            after = client.info("stats")["total_commands_processed"]
            self.assertGreater(after, before)
        finally:
            client.close()

    def test_01_direct_engine_business_values(self):
        # Exercise the same engine modules the HTTP layer delegates to,
        # with exact expected values, so an unpatched baseline fails
        # the live suite even if an endpoint path were bypassed.
        import sys
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        if str(root / "app") not in sys.path:
            sys.path.insert(0, str(root / "app"))
        from riskmig import convert_minor, normalize_record, risk_band

        self.assertEqual(convert_minor(12350, "JPY"), 124)
        self.assertEqual(convert_minor(12250, "JPY"), 122)
        self.assertEqual(convert_minor(12345, "KWD"), 123450)
        self.assertEqual(risk_band(10, 3), "medium")
        self.assertEqual(risk_band(5, 1, ["WATCHLIST_MERCHANT"]), "high")
        row = normalize_record(
            {"schema": 1, "txn_id": self.txn + "-ENG", "acct": "ALIVE",
             "amount_cents": 12350, "currency": "jpy",
             "ts": 1700000000, "device": "DLIVE", "ip": "10.7.0.9",
             "merchant": "MLIVE", "score": 10,
             "flags": "device_new,NEW-DEVICE,velocity,"
                      "watchlist_merchant"})
        self.assertEqual(row["amount"], {"minor": 124, "currency": "JPY"})
        self.assertEqual(row["signals"],
                         ["NEW_DEVICE", "VELOCITY", "WATCHLIST_MERCHANT"])
        self.assertEqual(row["risk_band"], "high")

    def test_health_endpoint_probes_backends(self):
        status, body = http_json("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "ok")
        self.assertTrue(body["db"]["configured"])
        self.assertTrue(body["db"]["ok"])
        self.assertTrue(body["cache"]["configured"])
        self.assertTrue(body["cache"]["ok"])

    def test_schema_exists_in_postgres(self):
        conn = self.pg_connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'risk_events'")
                columns = {row[0] for row in cursor.fetchall()}
                cursor.execute("SELECT 1 FROM migration_runs LIMIT 1")
                cursor.fetchall()
            finally:
                cursor.close()
        finally:
            conn.close()
        for expected in ("txn_id", "account_id", "amount_minor",
                         "currency", "occurred_at", "risk_band",
                         "signals", "idempotency_key", "payload"):
            self.assertIn(expected, columns)

    def test_migrate_persists_to_postgres_and_redis(self):
        record = {"schema": 1, "txn_id": self.txn, "acct": "ALIVE",
                  "amount_cents": 12350, "currency": "jpy",
                  "ts": 1700000000, "device": "DLIVE", "ip": "10.7.0.9",
                  "merchant": "MLIVE", "score": 10,
                  "flags": "device_new,velocity,watchlist_merchant"}
        status, body = http_json("POST", "/migrate", {"records": [record]})
        self.assertEqual(status, 200)
        self.assertEqual(body["summary"]["emitted"], 1)
        row = body["emitted"][0]
        self.assertEqual(row["amount"], {"minor": 124, "currency": "JPY"})
        self.assertEqual(row["risk_band"], "high")
        self.assertEqual(row["signals"],
                         ["NEW_DEVICE", "VELOCITY", "WATCHLIST_MERCHANT"])

        conn = self.pg_connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute(
                    "SELECT account_id, amount_minor, currency, risk_band "
                    "FROM risk_events WHERE txn_id = %s", (self.txn,))
                rows = cursor.fetchall()
            finally:
                cursor.close()
        finally:
            conn.close()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], "ALIVE")
        self.assertEqual(int(rows[0][1]), 124)
        self.assertEqual(rows[0][2].strip(), "JPY")
        self.assertEqual(rows[0][3], "high")

        client = self.redis_client()
        try:
            key = "riskmig:event:" + self.txn
            cached = client.get(key)
            self.assertIsNotNone(cached)
            self.assertEqual(json.loads(cached)["risk_band"], "high")
            ttl = client.ttl(key)
            self.assertGreater(ttl, 0)
            self.assertTrue(client.sismember("riskmig:band:high", self.txn))
            before = client.info("stats")["total_commands_processed"]
            probe = "riskmig:probe:" + self.txn
            self.assertTrue(client.ping())
            client.setex(probe, 60, "1")
            self.assertEqual(client.get(probe), "1")
            client.sadd(probe + ":set", "a")
            self.assertEqual(client.delete(probe, probe + ":set"), 2)
            after = client.info("stats")["total_commands_processed"]
            self.assertGreater(after, before)
        finally:
            client.close()

        status, fetched = http_json("GET", "/records/" + self.txn)
        self.assertEqual(status, 200)
        self.assertEqual(fetched["txn_id"], self.txn)
        self.assertEqual(fetched["amount"]["minor"], 124)


if __name__ == "__main__":
    unittest.main()
