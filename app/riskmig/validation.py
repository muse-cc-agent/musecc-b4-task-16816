"""Primitive field checks shared by the engine and the HTTP layer.

These helpers answer narrow questions about one value at a time. The
order in which a record is checked, and which reason code wins when
several fields fail, is contract policy and belongs to the
engine, not to this module.
"""
import ipaddress


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def non_empty_text(value):
    return isinstance(value, str) and value.strip() != ""


def optional_text(value):
    """Normalize an optional field to text or None."""
    if value is None:
        return None
    if isinstance(value, str) and value.strip() == "":
        return None
    return value


def ip_ok(value):
    if value is None or value == "":
        return True
    if not isinstance(value, str):
        return False
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True


def score_int_ok(value):
    return is_int(value) and 0 <= value <= 100


def score_float_ok(value):
    return is_number(value) and 0.0 <= float(value) <= 1.0


def schema_of(record):
    """Schema marker of a record, defaulting a missing marker to 1."""
    if not isinstance(record, dict):
        return None
    return record.get("schema", 1)


def txn_of(record):
    if not isinstance(record, dict):
        return None
    txn = record.get("txn_id")
    return txn if non_empty_text(txn) else None
