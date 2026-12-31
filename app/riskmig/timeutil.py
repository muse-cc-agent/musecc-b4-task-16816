"""Epoch and ISO 8601 handling for event timestamps.

Input records carry epoch seconds. Output records carry an ISO 8601
UTC string with a Z suffix. All conversions go through here so the
format string exists exactly once in the package.
"""
from datetime import datetime, timezone

EPOCH_MIN = 946684800          # 2000-01-01T00:00:00Z
EPOCH_MAX = 4102444800         # 2100-01-01T00:00:00Z
ISO_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def in_range(ts):
    return isinstance(ts, int) and not isinstance(ts, bool) \
        and EPOCH_MIN <= ts <= EPOCH_MAX


def to_iso(ts):
    moment = datetime.fromtimestamp(int(ts), tz=timezone.utc)
    return moment.strftime(ISO_FORMAT)


def from_iso(text):
    """Parse the v2 timestamp format back to epoch seconds."""
    if not isinstance(text, str):
        raise ValueError("timestamp must be text")
    moment = datetime.strptime(text, ISO_FORMAT)
    return int(moment.replace(tzinfo=timezone.utc).timestamp())


def day_bucket(ts):
    """UTC calendar day of an epoch second, as YYYY-MM-DD."""
    moment = datetime.fromtimestamp(int(ts), tz=timezone.utc)
    return moment.strftime("%Y-%m-%d")


def hour_bucket(ts):
    moment = datetime.fromtimestamp(int(ts), tz=timezone.utc)
    return moment.strftime("%Y-%m-%dT%H")


def clamp_window(start_ts, end_ts):
    """Normalize a query window into the supported epoch range."""
    lo = max(EPOCH_MIN, min(int(start_ts), EPOCH_MAX))
    hi = max(lo, min(int(end_ts), EPOCH_MAX))
    return (lo, hi)
