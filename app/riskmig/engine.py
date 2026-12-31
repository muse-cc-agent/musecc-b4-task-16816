"""Legacy v1 to v2 risk event migration engine.

Implements the public API in instruction.md: currency conversion,
risk banding, single record normalization, file migration with
dedupe, tombstones, quarantine and checkpointing, and the record
batch entry point used by the HTTP service.
"""
import json
from pathlib import Path

from .checkpoint import final_payload, write_checkpoint
from .currency import exponent_for, normalize_code
from .errors import Quarantine
from .serialization import (idempotency_key, ndjson_bytes, sha256_bytes,
                            sha256_file)
from .signals import raw_tokens
from .timeutil import from_iso, in_range, to_iso
from .validation import ip_ok, non_empty_text, optional_text


def convert_minor(amount_cents, currency):
    exp = exponent_for(currency)
    if exp == 0:
        return amount_cents // 100
    if exp == 3:
        return amount_cents * 10
    return amount_cents


def risk_band(score, signal_count=0, signals=()):
    if score < 30:
        return "low"
    if score < 60:
        return "medium"
    if score < 85:
        return "high"
    return "critical"


def _signals_of(record):
    raw = record.get("signals") if record.get("schema", 1) == 2 \
        else record.get("flags")
    out = set()
    for token in raw_tokens(raw):
        cleaned = token.strip().upper().replace("-", "_").replace(" ", "_")
        if cleaned:
            out.add(cleaned)
    return sorted(out)


def _fields(record):
    if record.get("schema", 1) == 2:
        amount = record.get("amount") or {}
        return {"txn": record.get("txn_id"),
                "acct": record.get("account_id"),
                "cents": amount.get("minor"),
                "currency": amount.get("currency"),
                "ts": from_iso(record["occurred_at"])
                if record.get("occurred_at") else None,
                "score": int(float(record.get("risk_score", 0)) * 100),
                "device": record.get("device_id"), "ip": record.get("ip"),
                "merchant": record.get("merchant_id"), "v2": True}
    return {"txn": record.get("txn_id"), "acct": record.get("acct"),
            "cents": record.get("amount_cents"),
            "currency": record.get("currency"), "ts": record.get("ts"),
            "score": record.get("score"), "device": record.get("device"),
            "ip": record.get("ip"), "merchant": record.get("merchant"),
            "v2": False}


def normalize_record(record, seq=0):
    f = _fields(record)
    currency = normalize_code(f["currency"])
    minor = f["cents"] if f["v2"] else convert_minor(f["cents"], currency)
    occurred = to_iso(f["ts"])
    signals = _signals_of(record)
    return {"schema": 2, "txn_id": f["txn"], "account_id": f["acct"],
            "amount": {"minor": minor, "currency": currency},
            "occurred_at": occurred,
            "device_id": optional_text(f["device"]),
            "ip": optional_text(f["ip"]),
            "merchant_id": optional_text(f["merchant"]),
            "risk_score": round(f["score"] / 100, 4), "signals": signals,
            "risk_band": risk_band(f["score"], len(signals), signals),
            "idempotency_key": idempotency_key(
                f["txn"], f["acct"], minor, currency, occurred)}


def _validate(record):
    if not isinstance(record, dict):
        raise Quarantine("bad_json")
    schema = record.get("schema", 1)
    if schema not in (1, 2) or isinstance(schema, bool):
        raise Quarantine("unknown_schema", record.get("txn_id"))
    if not non_empty_text(record.get("txn_id")):
        raise Quarantine("missing_txn")
    txn = record["txn_id"]
    if record.get("deleted"):
        if not in_range(record.get("ts")):
            raise Quarantine("bad_ts", txn)
        return
    f = _fields(record)
    if not isinstance(f["currency"], str) or len(f["currency"]) != 3 \
            or not f["currency"].isalpha():
        raise Quarantine("bad_currency", txn)
    if not isinstance(f["cents"], int) \
            or isinstance(f["cents"], bool) or f["cents"] <= 0:
        raise Quarantine("bad_amount", txn)
    if not in_range(f["ts"]):
        raise Quarantine("bad_ts", txn)
    if not isinstance(f["score"], int) or not 0 <= f["score"] <= 100:
        raise Quarantine("bad_score", txn)
    if not non_empty_text(f["acct"]):
        raise Quarantine("bad_account", txn)
    if not ip_ok(f["ip"]):
        raise Quarantine("bad_ip", txn)


def _run(items):
    winners, tombstones, quarantine = {}, {}, []
    read = valid = 0
    for seq, item in items:
        read += 1
        if isinstance(item, str):
            try:
                record = json.loads(item)
            except ValueError:
                quarantine.append(Quarantine("bad_json").as_row(seq))
                continue
        else:
            record = item
        try:
            _validate(record)
        except Quarantine as err:
            quarantine.append(err.as_row(seq))
            continue
        except Exception:
            quarantine.append(Quarantine(
                "bad_json", record.get("txn_id")
                if isinstance(record, dict) else None).as_row(seq))
            continue
        if record.get("deleted"):
            txn = record["txn_id"]
            tombstones[txn] = max(tombstones.get(txn, 0), record["ts"])
            continue
        valid += 1
        row = normalize_record(record, seq)
        ts = _fields(record)["ts"]
        current = winners.get(row["txn_id"])
        if current is None or ts > current[0]:
            winners[row["txn_id"]] = (ts, row)
    rows, tombstoned = [], 0
    for txn, (ts, row) in winners.items():
        if tombstones.get(txn, -1) > ts:
            tombstoned += 1
        else:
            rows.append(row)
    rows.sort(key=lambda r: (r["txn_id"], r["occurred_at"]))
    summary = {"read": read, "emitted": len(rows),
               "quarantined": len(quarantine),
               "deduped": valid - len(winners),
               "tombstoned": tombstoned,
               "output_sha256": sha256_bytes(ndjson_bytes(rows)),
               "resumed": False}
    return rows, quarantine, summary


def process_records(records):
    rows, quarantine, summary = _run(list(enumerate(records)))
    return {"emitted": rows, "quarantined": quarantine, "summary": summary}


def migrate_file(input_path, output_path, quarantine_path,
                 checkpoint_path=None, batch_size=500, resume=False):
    if batch_size <= 0:
        raise ValueError("batch_size must be positive")
    items, seq = [], 0
    with open(input_path, "r", encoding="utf-8") as handle:
        for line in handle:
            items.append((seq, line))
            seq += 1
    rows, quarantine, summary = _run(
        [(s, line) for s, line in items if line.strip()])
    summary["read"] = len(items)
    Path(output_path).write_bytes(ndjson_bytes(rows))
    Path(quarantine_path).write_bytes(ndjson_bytes(quarantine))
    if checkpoint_path:
        write_checkpoint(checkpoint_path, final_payload(
            summary["read"], sha256_file(input_path),
            summary["output_sha256"], summary))
    return summary
