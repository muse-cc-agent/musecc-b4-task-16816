"""Error types and quarantine reason codes for the migration package.

Reason codes are part of the public contract. They appear in the
quarantine NDJSON stream, in HTTP responses, and in summary metrics,
so they are defined once here and imported everywhere else instead of
being spelled as string literals across the codebase.
"""

REASON_BAD_JSON = "bad_json"
REASON_UNKNOWN_SCHEMA = "unknown_schema"
REASON_MISSING_TXN = "missing_txn"
REASON_BAD_AMOUNT = "bad_amount"
REASON_BAD_CURRENCY = "bad_currency"
REASON_BAD_TS = "bad_ts"
REASON_BAD_SCORE = "bad_score"
REASON_BAD_ACCOUNT = "bad_account"
REASON_BAD_IP = "bad_ip"

ALL_REASONS = (
    REASON_BAD_JSON,
    REASON_UNKNOWN_SCHEMA,
    REASON_MISSING_TXN,
    REASON_BAD_AMOUNT,
    REASON_BAD_CURRENCY,
    REASON_BAD_TS,
    REASON_BAD_SCORE,
    REASON_BAD_ACCOUNT,
    REASON_BAD_IP,
)


class MigrationError(Exception):
    """Base class for errors raised by the migration package."""


class Quarantine(MigrationError):
    """A single input record cannot be migrated.

    Carries the stable reason code and, when known, the transaction id
    so the quarantine writer can emit a useful row without reparsing
    the original line.
    """

    def __init__(self, reason, txn_id=None):
        if reason not in ALL_REASONS:
            raise ValueError("unknown quarantine reason: %r" % (reason,))
        super().__init__(reason)
        self.reason = reason
        self.txn_id = txn_id

    def as_row(self, seq):
        return {"seq": seq, "reason": self.reason, "txn_id": self.txn_id}


class ConfigError(MigrationError):
    """Environment configuration is present but unusable."""


class StoreError(MigrationError):
    """The relational store could not complete an operation."""


class CacheError(MigrationError):
    """The cache could not complete an operation."""


class CheckpointError(MigrationError):
    """A checkpoint file exists but cannot be trusted."""


def reason_counts(rows):
    """Count quarantine rows by reason, always reporting every code."""
    counts = {reason: 0 for reason in ALL_REASONS}
    for row in rows:
        reason = row.get("reason") if isinstance(row, dict) else None
        if reason in counts:
            counts[reason] += 1
    return counts


def dominant_reason(rows):
    """Return the most frequent quarantine reason, or None if empty."""
    counts = reason_counts(rows)
    best = None
    best_n = 0
    for reason in ALL_REASONS:
        if counts[reason] > best_n:
            best = reason
            best_n = counts[reason]
    return best
