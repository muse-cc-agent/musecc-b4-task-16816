"""Command line entry: migrate and bench subcommands."""
import argparse
import json
import resource
import sys
import tempfile
import time
from pathlib import Path

from .engine import migrate_file
from .synthetic import generate_records


def main(argv=None):
    parser = argparse.ArgumentParser(prog="riskmig")
    sub = parser.add_subparsers(dest="cmd", required=True)
    mig = sub.add_parser("migrate")
    mig.add_argument("--input", required=True)
    mig.add_argument("--output", required=True)
    mig.add_argument("--quarantine", required=True)
    mig.add_argument("--checkpoint")
    mig.add_argument("--batch-size", type=int, default=500)
    mig.add_argument("--resume", action="store_true")
    bench = sub.add_parser("bench")
    bench.add_argument("--records", type=int, default=20000)
    bench.add_argument("--seed", type=int, default=16816)
    bench.add_argument("--batch-size", type=int, default=500)
    args = parser.parse_args(argv)
    if args.cmd == "migrate":
        summary = migrate_file(args.input, args.output, args.quarantine,
                               checkpoint_path=args.checkpoint,
                               batch_size=args.batch_size, resume=args.resume)
        print(json.dumps(summary, sort_keys=True))
        return 0
    records = generate_records(args.records, seed=args.seed)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in.ndjson"
        src.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
        start = time.perf_counter()
        summary = migrate_file(str(src), str(Path(tmp) / "out.ndjson"),
                               str(Path(tmp) / "q.ndjson"),
                               checkpoint_path=str(Path(tmp) / "ckpt.json"),
                               batch_size=args.batch_size)
        elapsed = time.perf_counter() - start
    report = {
        "records": len(records),
        "seed": args.seed,
        "batch_size": args.batch_size,
        "emitted": summary["emitted"],
        "quarantined": summary["quarantined"],
        "deduped": summary["deduped"],
        "tombstoned": summary["tombstoned"],
        "output_sha256": summary["output_sha256"],
        "elapsed_ms": round(elapsed * 1000, 3),
        "records_per_sec": round(len(records) / elapsed, 1) if elapsed else 0,
        "peak_rss_kb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
