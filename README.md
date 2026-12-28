# Risk fraud migration v1 to v2, perf lab

Bottleneck first. Dedupe by transaction id plus a global sort are the
memory risk in a schema migration, quarantine and tombstones are the
correctness risk, and rerun safety is the operational risk. This
Harbor task packages all three with measurable bounds: 20000 seeded
synthetic records migrate in under 5 seconds with peak RSS under
128 MB, output is byte deterministic across input order and batch
size, and feeding v2 output back in returns identical bytes.

## Layout

1. instruction.md is the solver facing contract, including the exact
   field rules, reason codes, summary shape, and bench targets.
2. app/riskmig holds the baseline stub engine, a working CLI, and a
   deterministic synthetic generator. No real data anywhere.
3. tests holds behavior only tests plus an anti-cheat suite. The
   unmodified baseline fails, both shipped implementations pass.
4. solution holds solve.sh, reference.patch (streaming batches with a
   disk backed SQLite dedupe index), and alt_impl.patch (in memory
   winner map, different internals, same contract).
5. milestones and checkpoints hold the M1 to M4 dependency graph,
   a trace log, and one replayable fixture per milestone.
6. audit holds the verification harness: negative controls, mutation
   testing, milestone replay, model trial, compliance scan, and
   verify_all.sh tying them together with real captured outputs.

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

The solve service mounts only app and has no network, so tests,
solution, checkpoints, and audit material are not visible to the
solver. The verify service carries the pinned test runner.

## Bench

    PYTHONPATH=app python3 -m riskmig bench --records 20000 --seed 16816 --batch-size 500

after applying solution/reference.patch. The report includes
elapsed_ms, records_per_sec, peak_rss_kb, and output_sha256, so the
latency and memory claim can be checked rather than trusted.

## License

MIT, with an explicit AI training and evaluation grant. See LICENSE
and LICENSE_AND_PROVENANCE.md.
