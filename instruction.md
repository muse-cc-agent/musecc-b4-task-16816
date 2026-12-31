# Risk event schema migration, v1 to v2 at scale, version 3.0.0

## Bottleneck profile and targets

Read this first, because the shape of the solution follows from it.
Dedupe by transaction id and the final global sort are the two
operations that want unbounded memory. Quarantine routing, tombstone
handling, and currency exponent conversion are the correctness risks.
Everything else is field mapping.

Measurable targets for a correct solution:

1. Streaming input in bounded batches. Resident memory must track
   batch_size, not input size. A disk backed index or an equivalent
   bounded structure is the expected shape for the reference path.
2. Bench target: 20000 synthetic records, seed 16816, batch 500,
   completes in under 5 seconds on a typical CI core with peak RSS
   under 128 MB. The bench command reports elapsed_ms,
   records_per_sec, and peak_rss_kb so the claim is checkable.
3. Determinism: same input bytes and same seed produce byte identical
   output and the same output_sha256, regardless of input order for
   records with distinct timestamps, and regardless of batch_size.
4. Idempotence: feeding v2 output back through the migration returns
   byte identical output. A migration you cannot rerun is a liability.

## Your task

Implement the migration contract in app/riskmig/engine.py. The
surrounding package is provided: configuration, currency and signal
data, serialization, checkpoint IO, the PostgreSQL store, the Redis
cache, the HTTP service, and the deterministic synthetic generator.
The engine is the part that must satisfy every rule below. Do not
read grading material from application code, and do not hardcode
fixture ids.

Public API:

    convert_minor(amount_cents, currency) -> int
    risk_band(score, signal_count=0, signals=()) -> str
    normalize_record(record, seq=0) -> dict
    migrate_file(input_path, output_path, quarantine_path,
                 checkpoint_path=None, batch_size=500, resume=False) -> dict
    process_records(records) -> {"emitted": [...], "quarantined": [...],
                                 "summary": {...}}

CLI:

    python3 -m riskmig migrate --input in.ndjson --output out.ndjson --quarantine q.ndjson [--checkpoint c.json] [--batch-size N] [--resume]
    python3 -m riskmig bench --records 20000 --seed 16816 --batch-size 500
    python3 -m riskmig serve [--host H] [--port P]
    python3 -m riskmig health

Both print one JSON object on stdout. migrate prints the summary.
bench prints records, seed, batch_size, emitted, quarantined,
deduped, tombstoned, output_sha256, elapsed_ms, records_per_sec,
and peak_rss_kb.

## Input format, legacy v1

One JSON object per line, NDJSON. Blank lines are skipped and do not
count as read. A missing schema field means schema 1.

    {"schema":1,"txn_id":"T1","acct":"A1","amount_cents":12345,
     "currency":"usd","ts":1700000000,"device":"D1","ip":"10.0.0.9",
     "merchant":"M1","score":73,"flags":"velocity,geo_mismatch"}

amount_cents is always hundredths of the major unit in v1, whatever
the currency. ts is epoch seconds UTC. score is an integer 0 to 100.
flags is a comma separated string or a list. device, ip, and merchant
are optional.

A tombstone line deletes a transaction:

    {"schema":1,"txn_id":"T1","deleted":true,"ts":1700000500}

Schema 2 records in the output format below are also accepted as
input, which is what makes reruns idempotent.

## Output format, v2

One JSON object per line, keys sorted, compact separators, sorted by
occurred_at then txn_id:

    {"account_id":"A1","amount":{"currency":"USD","minor":12345},
     "device_id":"D1","idempotency_key":"<32 hex chars>",
     "ip":"10.0.0.9","merchant_id":"M1",
     "occurred_at":"2023-11-14T22:13:20Z","risk_band":"high",
     "risk_score":0.73,"schema":2,
     "signals":["GEO_MISMATCH","VELOCITY"],"txn_id":"T1"}

Field rules:

1. currency is uppercased. minor converts amount_cents by currency
   exponent: JPY, KRW, VND, CLP have exponent 0, so minor is
   amount_cents divided by 100 rounded half to even. BHD, KWD, OMR,
   JOD, TND have exponent 3, so minor is amount_cents times 10. All
   other currencies keep amount_cents. A converted minor at or below
   zero is quarantined as bad_amount.
2. occurred_at is ts rendered as ISO 8601 UTC with a Z suffix.
3. risk_score is score divided by 100. For v2 input it is read back
   and the integer score is recovered by rounding times 100.
4. signals are mapped, deduplicated, and sorted. Known aliases:
   velocity to VELOCITY, geo_mismatch to GEO_MISMATCH, device_new and
   new_device to NEW_DEVICE, proxy_exit to PROXY_EXIT, amount_spike to
   AMOUNT_SPIKE, credential_risk to CREDENTIAL_RISK,
   watchlist_merchant to WATCHLIST_MERCHANT. Unknown tokens are
   uppercased with hyphens and spaces turned into underscores. Empty
   tokens are dropped.
5. risk_band comes from the integer score: below 30 low, below 60
   medium, below 85 high, otherwise critical. Three or more signals
   escalate one band, capped at critical. A WATCHLIST_MERCHANT
   signal forces at least high.
6. Optional device, ip, and merchant become device_id, ip, and
   merchant_id, or null when missing or empty.
7. idempotency_key is the first 32 hex chars of the SHA-256 of
   txn_id, account_id, minor, currency, and occurred_at joined by
   pipe characters, in that order.

## Dedupe, tombstones, quarantine

1. Dedupe by txn_id. The winner is the record with the greatest ts.
   Ties go to the later line in the file. deduped in the summary is
   the number of valid records that lost to another record with the
   same txn_id.
2. A tombstone removes the winning record when the tombstone ts is
   greater than or equal to the winner ts. An older tombstone is
   ignored. tombstoned counts removed winners. Multiple tombstones
   for one txn_id keep the greatest ts.
3. Invalid lines go to the quarantine file, one JSON object per line
   with seq (zero based line number in the input file), reason, and
   txn_id (null when unknown), sorted by seq. Validation order is
   fixed so reason codes are stable: bad_json, unknown_schema,
   missing_txn, then for tombstones bad_ts, otherwise bad_amount,
   bad_currency, bad_ts, bad_score, bad_account, bad_ip.
4. Amount must be a positive integer. Booleans and floats are
   bad_amount. Currency must be exactly three letters. ts must be an
   integer epoch between 2000-01-01 and 2100-01-01 UTC. Score must
   be an integer 0 to 100, or for v2 a number 0 to 1. Account must be
   non-empty. A present ip must parse as an IP address. Schema must
   be 1 or 2.

## Summary, checkpoint, resume

migrate_file returns, and the CLI prints:

    {"read":N,"emitted":N,"quarantined":N,"deduped":N,
     "tombstoned":N,"output_sha256":"<hex>","resumed":false}

read counts non-blank lines. output_sha256 is over the output file
bytes. batch_size must be positive, otherwise ValueError.

When checkpoint_path is given, progress checkpoints are written as
batches complete and a final checkpoint records completed true,
processed, input_sha256, output_sha256, and the summary. With
resume true and a completed checkpoint whose input and output hashes
still match the files on disk, return the stored summary with
resumed true and do not rewrite output. With an incomplete or stale
checkpoint, reprocess from scratch so partial output is replaced
cleanly and no record is duplicated.

## Milestones

M1 schema mapping and currency exponents. M2 dedupe, tombstones, and
quarantine. M3 checkpoint, resume, idempotence, and the bench bound.
M4 integrity and compliance audit. The dependency graph is in
milestones/DAG.json and a replayable checkpoint fixture sits in each
checkpoints/mN directory.

## Live infrastructure contract

The compose stack runs real services on an internal bridge network:
PostgreSQL 16.4 as db, Redis 7.2 as cache, the HTTP API as api, a
solve service mounting only the application source, and a verify
service that depends on db, cache, and api being healthy. The image
installs requirements.lock, which pins pg8000 1.31.2 and redis
5.2.1 plus their transitive dependencies, all permissively licensed.

Behavior with infrastructure configured:

1. When PGHOST is set, emitted events are upserted into the
   risk_events table through pg8000.dbapi and each run is recorded
   in migration_runs. The schema is created by db/init/001_schema.sql.
2. When REDIS_HOST is set, each emitted event is cached with setex
   under riskmig:event:<txn_id> with a bounded TTL, indexed in the
   riskmig:band:<band> set, and the last summary is cached under
   riskmig:last_summary, all through redis.Redis over TCP.
3. The api service listens on port 8080 with a ThreadingHTTPServer.
   GET /health performs a real SELECT 1 against PostgreSQL and a
   real PING against Redis. POST /migrate accepts a JSON body with a
   records list and returns the summary, emitted rows, and quarantine
   rows. GET /records/<txn_id> reads one event back. GET /records
   pages recent events. GET /summary reports metrics.
4. HTTP handling reaches the engine through an injected late bound
   callback, so HTTP results always match library results for the
   installed engine build.
5. Without PGHOST and REDIS_HOST the store and cache fall back to in
   process maps so unit tests and the bench run offline. The bench
   never persists. A configured but unreachable backend is an error,
   never a silent fallback.

## Constraints

Application code may use the Python standard library plus the pinned
pg8000 and redis drivers. No subprocess, no reading grading
material, no real customer data, no secrets. All data in this task
is synthetic and seeded.
