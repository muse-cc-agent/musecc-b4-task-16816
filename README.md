# Risk event migration v1 to v2, perf lab, version 3.0.0

Bottleneck first. Dedupe by transaction id plus a global sort are the
memory risk in a schema migration, quarantine and tombstones are the
correctness risk, and rerun safety is the operational risk. This task
packages all three with measurable bounds: 20000 seeded synthetic
records migrate in under 5 seconds with peak RSS under 128 MB, output
is byte deterministic across input order and batch size, and feeding
v2 output back in returns identical bytes. Version 3 adds real
infrastructure: PostgreSQL 16.4 through pg8000, Redis 7.2 through
redis-py, and a ThreadingHTTPServer API, all on an internal compose
network with health gated verification.

## Layout

1. instruction.md is the solver facing contract, including field
   rules, reason codes, summary shape, bench targets, and the live
   infrastructure behavior.
2. app/riskmig holds the engine plus configuration, currency and
   signal data, serialization, checkpoint IO, metrics, the Postgres
   store, the Redis cache, health probing, the HTTP service, and the
   deterministic synthetic generator. No real data anywhere.
3. db/init/001_schema.sql creates the risk_events and migration_runs
   tables. fixtures holds a small hand written sample input.
4. tests holds behavior tests, an integrity suite, offline HTTP
   service tests, and live integration tests that run when
   REQUIRE_LIVE_INFRA=1 or PGHOST is set.
5. solution holds solve.sh, reference.patch (streaming batches with a
   disk backed SQLite dedupe index), and alt_impl.patch (in memory
   winner map, different internals, same contract).
6. milestones and checkpoints hold the M1 to M4 dependency graph and
   one replayable fixture with a verify.sh per milestone.
7. audit holds the verification harness: negative controls, mutation
   testing, milestone replay, compliance scan, and verify_all.sh.

## Run it locally, no Docker needed

    bash audit/verify_all.sh

That checks the baseline fails, applies each implementation in a
throwaway copy, runs the full suite against both, runs negative
controls and milestone replay, scans compliance, and verifies
audit/SHA256SUMS. Add the mutation run with:

    python3 audit/run_mutants.py

## Run it in containers

    docker compose run --rm solve
    docker compose run --rm verify

The solve service mounts only the starting source and has no network. The verify
service runs on the internal bridge network, depends on db, cache,
and api being healthy, and runs the full suite including live
integration tests against real PostgreSQL, Redis, and HTTP. The api
service serves GET /health, POST /migrate, GET /records/<txn_id>,
GET /records, and GET /summary on port 8080 inside the network.

## Bench

    PYTHONPATH=app python3 -m riskmig bench --records 20000 --seed 16816 --batch-size 500

after applying solution/reference.patch. The report includes
elapsed_ms, records_per_sec, peak_rss_kb, and output_sha256, so the
latency and memory claim can be checked rather than trusted.

## License

MIT, with an explicit AI training and evaluation grant. See LICENSE
and LICENSE_AND_PROVENANCE.md. Runtime drivers pg8000 and redis and
their transitive dependencies are permissively licensed and pinned
in requirements.lock.
