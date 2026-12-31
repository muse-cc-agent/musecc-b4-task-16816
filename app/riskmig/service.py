"""Service wiring: engine callback, store, cache, metrics, health.

This is the composition root. It builds the store and cache from
settings, holds the metrics registry, and exposes the operations the
HTTP layer and the CLI share. The engine is reached through a late
bound callback that resolves the installed engine module attribute at
call time, so replacing the engine implementation changes HTTP and
CLI behavior together with no other wiring change.
"""
import json

from . import engine
from .cache import build_cache
from .config import load_settings
from .events import summarize_rows
from .health import is_healthy, probe
from .http_service import route_table
from .logging_setup import get_logger, log_event
from .metrics import Metrics
from .serialization import read_ndjson
from .store import build_store


class ServiceContext:
    def __init__(self, settings=None, store=None, cache=None,
                 process_records=None):
        self.settings = settings or load_settings()
        self.store = store or build_store(self.settings)
        self.cache = cache or build_cache(self.settings)
        self.metrics = Metrics()
        self.logger = get_logger()
        self._process_records = process_records or (
            lambda records: engine.process_records(records))
        self._recent = []
        self._last_summary = None

    def routes(self):
        return route_table()

    def health(self):
        report = probe(self.settings, self.store, self.cache)
        report["healthy"] = is_healthy(report)
        return report

    def summary(self):
        return {
            "metrics": self.metrics.snapshot(),
            "last_summary": self._last_summary,
            "stored_events": self.store.count_events(),
            "config": self.settings.public_dict(),
            "routes": self.routes(),
            "recent": summarize_rows(self._recent),
        }

    def _persist(self, rows, summary):
        stored = self.store.upsert_events(rows)
        cached = self.cache.put_events(rows, self.settings.cache_ttl)
        self.store.record_run(summary)
        self.cache.put_summary(summary, self.settings.cache_ttl)
        return stored, cached

    def migrate_records(self, records):
        result = self._process_records(records)
        rows = result["emitted"]
        summary = result["summary"]
        stored, cached = self._persist(rows, summary)
        self._recent = rows[-1000:]
        self._last_summary = summary
        self.metrics.observe_summary(summary)
        log_event(self.logger, "migrate_records", emitted=len(rows),
                  stored=stored, cached=cached)
        return {"summary": summary, "emitted": rows,
                "quarantined": result["quarantined"],
                "stored": stored, "cached": cached}

    def persist_file_output(self, output_path, summary):
        rows = read_ndjson(output_path)
        stored, cached = self._persist(rows, summary)
        self._recent = rows[-1000:]
        self._last_summary = summary
        self.metrics.observe_summary(summary)
        log_event(self.logger, "persist_file_output", emitted=len(rows),
                  stored=stored, cached=cached)
        return {"stored": stored, "cached": cached}

    def get_event(self, txn_id):
        cached = self.cache.get_event(txn_id)
        if cached:
            try:
                return json.loads(cached)
            except ValueError:
                pass
        return self.store.get_event(txn_id)

    def list_events(self, page):
        return page.envelope(list(self._recent))


def build_context(settings=None):
    return ServiceContext(settings=settings)
