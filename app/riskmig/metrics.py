"""Counters and bench reporting.

The bench contract is measurable: elapsed time, throughput, and peak
resident memory are reported from the same process that did the work.
This module owns those measurements plus the simple counter registry
the service layer exposes on its summary endpoint.
"""
import resource
import time
from collections import Counter


class Metrics:
    def __init__(self):
        self._counters = Counter()
        self._started = time.perf_counter()

    def incr(self, name, amount=1):
        self._counters[name] += amount

    def observe_summary(self, summary):
        for key in ("read", "emitted", "quarantined", "deduped",
                    "tombstoned"):
            if key in summary:
                self._counters["migration_" + key] += int(summary[key])
        self._counters["migrations_total"] += 1

    def snapshot(self):
        return {
            "counters": dict(sorted(self._counters.items())),
            "uptime_s": round(time.perf_counter() - self._started, 3),
            "peak_rss_kb": peak_rss_kb(),
        }


def peak_rss_kb():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss


def bench_report(records, seed, batch_size, summary, elapsed_s):
    return {
        "records": int(records),
        "seed": int(seed),
        "batch_size": int(batch_size),
        "emitted": summary["emitted"],
        "quarantined": summary["quarantined"],
        "deduped": summary["deduped"],
        "tombstoned": summary["tombstoned"],
        "output_sha256": summary["output_sha256"],
        "elapsed_ms": round(elapsed_s * 1000, 3),
        "records_per_sec": round(records / elapsed_s, 1) if elapsed_s else 0,
        "peak_rss_kb": peak_rss_kb(),
    }


def format_duration(elapsed_s):
    """Human readable duration for log lines, not for JSON reports."""
    if elapsed_s < 1:
        return "%.1fms" % (elapsed_s * 1000)
    if elapsed_s < 60:
        return "%.2fs" % elapsed_s
    minutes = int(elapsed_s // 60)
    seconds = elapsed_s - minutes * 60
    return "%dm%.1fs" % (minutes, seconds)


def throughput(records, elapsed_s):
    """Records per second with a guard against a zero clock reading."""
    if elapsed_s <= 0:
        return 0.0
    return round(records / elapsed_s, 1)
