"""Deterministic synthetic legacy risk records. No real customer data.

Seeded and stable for a given seed because draws from random.Random
happen in a fixed order. The mix includes duplicate transaction ids,
tombstones, zero and three exponent currencies, aliased signal
spellings, and a small share of invalid amounts so the bench
exercises the same paths as the correctness suite.
"""
import json
import random

_CURRENCIES = ["usd", "eur", "gbp", "jpy", "kwd", "sgd", "krw", "bhd"]
_FLAGS = ["velocity", "geo_mismatch", "device_new", "proxy_exit",
          "amount_spike", "credential_risk", "watchlist_merchant",
          "new_device", ""]


def generate_records(n, seed=16816):
    if n < 0:
        raise ValueError("n must be non-negative")
    rng = random.Random(seed)
    out = []
    for i in range(n):
        txn = "TX%06d" % (i // 2 if i % 17 == 16 and i else i)
        rec = {
            "schema": 1, "txn_id": txn,
            "acct": "AC%05d" % rng.randrange(0, max(1, n // 3 + 1)),
            "amount_cents": rng.randrange(1, 500000),
            "currency": rng.choice(_CURRENCIES),
            "ts": 1700000000 + rng.randrange(0, 86400 * 30),
            "device": "DV%04d" % rng.randrange(0, 2000),
            "ip": "10.%d.%d.%d" % (rng.randrange(256), rng.randrange(256),
                                   rng.randrange(1, 255)),
            "merchant": "MR%04d" % rng.randrange(0, 800),
            "score": rng.randrange(0, 101),
            "flags": ",".join(rng.sample(_FLAGS, rng.randrange(0, 4))),
        }
        if i % 101 == 100:
            rec["amount_cents"] = -5
        if i % 211 == 210:
            out.append({"schema": 1, "txn_id": "TX%06d" % max(0, i - 5),
                        "deleted": True, "ts": 1700000000 + 86400 * 31})
        out.append(rec)
    return out


def generate_ndjson(n, seed=16816):
    return "".join(json.dumps(rec) + "\n"
                   for rec in generate_records(n, seed=seed))


def generate_tombstones(txn_ids, ts=1700000000 + 86400 * 31):
    """Tombstone lines for the given transaction ids at one instant."""
    return [{"schema": 1, "txn_id": txn, "deleted": True, "ts": ts}
            for txn in txn_ids]
