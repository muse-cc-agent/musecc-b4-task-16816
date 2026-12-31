"""Aggregations over migrated v2 events for summary reporting.

Pure functions over emitted rows: band distribution, currency totals,
signal frequency, and score percentiles. The service layer uses them
for its summary endpoint; they are also handy in notebooks when
inspecting a migration output file without loading a database.
"""
from collections import Counter

from .currency import format_minor
from .signals import severity_of

BAND_ORDER = ("low", "medium", "high", "critical")


def band_distribution(rows):
    counts = Counter(row.get("risk_band") for row in rows)
    return {band: counts.get(band, 0) for band in BAND_ORDER}


def currency_totals(rows):
    totals = {}
    for row in rows:
        amount = row.get("amount") or {}
        code = amount.get("currency", "")
        entry = totals.setdefault(code, {"count": 0, "minor_total": 0})
        entry["count"] += 1
        entry["minor_total"] += int(amount.get("minor", 0))
    for code, entry in totals.items():
        entry["formatted_total"] = format_minor(entry["minor_total"], code)
    return dict(sorted(totals.items()))


def signal_frequency(rows):
    counts = Counter()
    for row in rows:
        counts.update(row.get("signals") or [])
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def score_percentile(rows, pct):
    if not rows:
        return None
    scores = sorted(float(row.get("risk_score", 0)) for row in rows)
    rank = min(len(scores) - 1, max(0, int(round(pct / 100 * len(scores))) - 1))
    return scores[rank]


def summarize_rows(rows):
    return {
        "events": len(rows),
        "bands": band_distribution(rows),
        "currencies": currency_totals(rows),
        "signals": signal_frequency(rows),
        "severity_total": sum(severity_of(row.get("signals") or [])
                              for row in rows),
        "score_p50": score_percentile(rows, 50),
        "score_p95": score_percentile(rows, 95),
    }


def top_accounts(rows, limit=5):
    """Accounts with the most migrated events, ties broken by id."""
    counts = Counter(row.get("account_id") for row in rows)
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], str(kv[0])))
    return [{"account_id": account, "events": count}
            for account, count in ranked[:limit]]


def high_risk_rows(rows):
    """Rows at high or critical band, in input order."""
    return [row for row in rows
            if row.get("risk_band") in ("high", "critical")]
