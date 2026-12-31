"""Cache layer for migrated events and run summaries.

When REDIS_HOST is configured this uses the redis-py client over TCP:
ping for health, setex for event payloads with a bounded TTL, get for
read through, delete for invalidation, and sadd for the per band
index sets. Clients are closed in finally blocks. Without a host it
falls back to a small in process map with the same interface, used
only by offline tests and the bench.
"""
import time

from .errors import CacheError
from .retry import RetryPolicy, call_with_retry
from .serialization import dumps_canonical

EVENT_PREFIX = "riskmig:event:"
SUMMARY_KEY = "riskmig:last_summary"
BAND_PREFIX = "riskmig:band:"


def event_key(txn_id):
    return EVENT_PREFIX + str(txn_id)


def band_key(band):
    return BAND_PREFIX + str(band)


class RedisCache:
    """Live cache backed by redis.Redis connections."""

    def __init__(self, settings):
        self._settings = settings

    def _client(self):
        import redis

        s = self._settings
        client = redis.Redis(host=s.redis_host, port=s.redis_port,
                             db=s.redis_db, decode_responses=True,
                             socket_connect_timeout=2, socket_timeout=5)
        call_with_retry(client.ping, RetryPolicy(attempts=5,
                                                 base_delay_s=0.2))
        return client

    def ping(self):
        client = self._client()
        try:
            return bool(client.ping())
        finally:
            client.close()

    def put_event(self, row, ttl):
        client = self._client()
        try:
            client.setex(event_key(row["txn_id"]), ttl,
                         dumps_canonical(row))
            client.sadd(band_key(row["risk_band"]), row["txn_id"])
        except Exception as exc:
            raise CacheError(str(exc))
        finally:
            client.close()

    def put_events(self, rows, ttl):
        if not rows:
            return 0
        client = self._client()
        try:
            pipe = client.pipeline()
            for row in rows:
                pipe.setex(event_key(row["txn_id"]), ttl,
                           dumps_canonical(row))
                pipe.sadd(band_key(row["risk_band"]), row["txn_id"])
            pipe.execute()
            return len(rows)
        except Exception as exc:
            raise CacheError(str(exc))
        finally:
            client.close()

    def get_event(self, txn_id):
        client = self._client()
        try:
            return client.get(event_key(txn_id))
        finally:
            client.close()

    def delete_event(self, txn_id):
        client = self._client()
        try:
            return int(client.delete(event_key(txn_id)))
        finally:
            client.close()

    def put_summary(self, summary, ttl):
        client = self._client()
        try:
            client.setex(SUMMARY_KEY, ttl, dumps_canonical(summary))
        finally:
            client.close()

    def get_summary(self):
        client = self._client()
        try:
            return client.get(SUMMARY_KEY)
        finally:
            client.close()


class MemoryCache:
    """Offline fallback with TTL bookkeeping and set semantics."""

    def __init__(self):
        self._values = {}
        self._sets = {}

    def ping(self):
        return True

    def _set(self, key, value, ttl):
        self._values[key] = (value, time.time() + ttl)

    def _get(self, key):
        item = self._values.get(key)
        if not item:
            return None
        value, expires = item
        if time.time() > expires:
            del self._values[key]
            return None
        return value

    def put_event(self, row, ttl):
        self._set(event_key(row["txn_id"]), dumps_canonical(row), ttl)
        self._sets.setdefault(band_key(row["risk_band"]), set()).add(
            row["txn_id"])

    def put_events(self, rows, ttl):
        for row in rows:
            self.put_event(row, ttl)
        return len(rows)

    def get_event(self, txn_id):
        return self._get(event_key(txn_id))

    def delete_event(self, txn_id):
        return 1 if self._values.pop(event_key(txn_id), None) else 0

    def put_summary(self, summary, ttl):
        self._set(SUMMARY_KEY, dumps_canonical(summary), ttl)

    def get_summary(self):
        return self._get(SUMMARY_KEY)


def build_cache(settings):
    if settings.live_cache:
        return RedisCache(settings)
    return MemoryCache()
