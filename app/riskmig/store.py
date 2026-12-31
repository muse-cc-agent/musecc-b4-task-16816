"""Relational persistence for migrated risk events.

When PGHOST is configured this talks to a real PostgreSQL server
through the pg8000 DB-API driver: one short lived connection per
operation, explicit cursor and connection close in finally blocks,
and parameterized SQL throughout. When no host is configured it falls
back to an in process dictionary so offline unit tests and the bench
run without infrastructure. The fallback never engages when a host
is set; a failed live connection is an error, not a silent downgrade.
"""
import json

from .errors import StoreError
from .retry import RetryPolicy, call_with_retry
from .serialization import dumps_canonical

UPSERT_SQL = """
INSERT INTO risk_events (
    txn_id, account_id, amount_minor, currency, occurred_at,
    risk_score, risk_band, signals, device_id, ip, merchant_id,
    idempotency_key, payload)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s::jsonb)
ON CONFLICT (txn_id) DO UPDATE SET
    account_id = EXCLUDED.account_id,
    amount_minor = EXCLUDED.amount_minor,
    currency = EXCLUDED.currency,
    occurred_at = EXCLUDED.occurred_at,
    risk_score = EXCLUDED.risk_score,
    risk_band = EXCLUDED.risk_band,
    signals = EXCLUDED.signals,
    device_id = EXCLUDED.device_id,
    ip = EXCLUDED.ip,
    merchant_id = EXCLUDED.merchant_id,
    idempotency_key = EXCLUDED.idempotency_key,
    payload = EXCLUDED.payload,
    updated_at = now()
"""

SELECT_SQL = "SELECT payload FROM risk_events WHERE txn_id = %s"
COUNT_SQL = "SELECT count(*) FROM risk_events"
RUN_SQL = "INSERT INTO migration_runs (summary) VALUES (%s::jsonb)"


def _row_params(row):
    return (
        row["txn_id"], row["account_id"], row["amount"]["minor"],
        row["amount"]["currency"], row["occurred_at"], row["risk_score"],
        row["risk_band"], dumps_canonical(row["signals"]),
        row.get("device_id"), row.get("ip"), row.get("merchant_id"),
        row["idempotency_key"], dumps_canonical(row),
    )


class PostgresStore:
    """Live store backed by pg8000.dbapi connections."""

    def __init__(self, settings):
        self._settings = settings

    def _connect(self):
        import pg8000.dbapi

        s = self._settings
        return call_with_retry(
            lambda: pg8000.dbapi.connect(
                host=s.pg_host, port=s.pg_port, database=s.pg_database,
                user=s.pg_user, password=s.pg_password),
            RetryPolicy(attempts=5, base_delay_s=0.2))

    def ping(self):
        conn = self._connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute("SELECT 1")
                row = cursor.fetchone()
                return bool(row) and row[0] == 1
            finally:
                cursor.close()
        finally:
            conn.close()

    def upsert_events(self, rows):
        if not rows:
            return 0
        conn = self._connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.executemany(UPSERT_SQL, [_row_params(r) for r in rows])
                conn.commit()
                return len(rows)
            except Exception as exc:
                conn.rollback()
                raise StoreError(str(exc))
            finally:
                cursor.close()
        finally:
            conn.close()

    def record_run(self, summary):
        conn = self._connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute(RUN_SQL, (dumps_canonical(summary),))
                conn.commit()
            except Exception as exc:
                conn.rollback()
                raise StoreError(str(exc))
            finally:
                cursor.close()
        finally:
            conn.close()

    def get_event(self, txn_id):
        conn = self._connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute(SELECT_SQL, (txn_id,))
                row = cursor.fetchone()
                if not row:
                    return None
                payload = row[0]
                return json.loads(payload) if isinstance(payload, str) else payload
            finally:
                cursor.close()
        finally:
            conn.close()

    def count_events(self):
        conn = self._connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute(COUNT_SQL)
                return int(cursor.fetchone()[0])
            finally:
                cursor.close()
        finally:
            conn.close()


class MemoryStore:
    """Offline fallback with the same interface as PostgresStore."""

    def __init__(self):
        self._events = {}
        self._runs = []

    def ping(self):
        return True

    def upsert_events(self, rows):
        for row in rows:
            self._events[row["txn_id"]] = dict(row)
        return len(rows)

    def record_run(self, summary):
        self._runs.append(dict(summary))

    def get_event(self, txn_id):
        row = self._events.get(txn_id)
        return dict(row) if row else None

    def count_events(self):
        return len(self._events)


def build_store(settings):
    if settings.live_db:
        return PostgresStore(settings)
    return MemoryStore()
