"""Canonical JSON and NDJSON encoding.

Byte determinism is a contract property: the same logical output must
serialize to the same bytes on every run. That means sorted keys,
compact separators, UTF-8, and one trailing newline per record,
applied in exactly one place.
"""
import hashlib
import json
from pathlib import Path


def dumps_canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def ndjson_bytes(rows):
    return "".join(dumps_canonical(row) + "\n" for row in rows).encode("utf-8")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_ndjson(path, rows):
    data = ndjson_bytes(rows)
    Path(path).write_bytes(data)
    return sha256_bytes(data)


def read_ndjson(path):
    rows = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def idempotency_key(txn_id, account_id, minor, currency, occurred_at):
    material = "|".join([str(txn_id), str(account_id), str(minor),
                         str(currency), str(occurred_at)])
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:32]
