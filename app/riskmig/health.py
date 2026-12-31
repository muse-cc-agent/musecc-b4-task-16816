"""Health probing for the store and cache layers.

The probe performs a real round trip on each configured backend: a
SELECT 1 against PostgreSQL and a PING against Redis. In offline mode
the in process fallbacks answer immediately and the report says so,
so a green health response never disguises missing infrastructure
when live infrastructure was required.
"""


def probe(settings, store, cache):
    report = {
        "status": "ok",
        "db": {"configured": settings.live_db, "ok": False},
        "cache": {"configured": settings.live_cache, "ok": False},
        "config": settings.public_dict(),
    }
    try:
        report["db"]["ok"] = bool(store.ping())
    except Exception as exc:
        report["db"]["error"] = type(exc).__name__
    try:
        report["cache"]["ok"] = bool(cache.ping())
    except Exception as exc:
        report["cache"]["error"] = type(exc).__name__
    if settings.require_live_infra and not (
            settings.live_db and settings.live_cache):
        report["status"] = "degraded"
    if not (report["db"]["ok"] and report["cache"]["ok"]):
        report["status"] = "degraded"
    return report


def is_healthy(report):
    return report.get("status") == "ok"
