"""Command line entry: migrate, bench, serve, and health subcommands.

migrate and bench print one JSON object on stdout. When PGHOST or
REDIS_HOST is configured, migrate also persists emitted events to
PostgreSQL and caches them in Redis through the service layer; bench
never persists, it only measures. serve runs the HTTP API on a real
TCP port with the engine reached through the service callback.
"""
import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

from .config import load_settings
from .engine import migrate_file
from .http_service import serve as serve_http
from .logging_setup import get_logger, log_event
from .metrics import bench_report
from .serialization import dumps_canonical
from .service import build_context
from .synthetic import generate_records


def _parser():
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
    srv = sub.add_parser("serve")
    srv.add_argument("--host", default=None)
    srv.add_argument("--port", type=int, default=None)
    sub.add_parser("health")
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    settings = load_settings()
    logger = get_logger()
    if args.cmd == "health":
        context = build_context(settings)
        print(dumps_canonical(context.health()))
        return 0
    if args.cmd == "serve":
        context = build_context(settings)
        host = args.host or settings.api_host
        port = args.port or settings.api_port
        log_event(logger, "serve", host=host, port=port,
                  live_db=settings.live_db,
                  live_cache=settings.live_cache)
        return serve_http(host, port, context)
    if args.cmd == "migrate":
        summary = migrate_file(args.input, args.output, args.quarantine,
                               checkpoint_path=args.checkpoint,
                               batch_size=args.batch_size,
                               resume=args.resume)
        if settings.live_db or settings.live_cache:
            context = build_context(settings)
            context.persist_file_output(args.output, summary)
        print(dumps_canonical(summary))
        return 0
    records = generate_records(args.records, seed=args.seed)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in.ndjson"
        src.write_text("".join(json.dumps(r) + "\n" for r in records),
                       encoding="utf-8")
        start = time.perf_counter()
        summary = migrate_file(str(src), str(Path(tmp) / "out.ndjson"),
                               str(Path(tmp) / "q.ndjson"),
                               checkpoint_path=str(Path(tmp) / "ckpt.json"),
                               batch_size=args.batch_size)
        elapsed = time.perf_counter() - start
    print(dumps_canonical(bench_report(
        len(records), args.seed, args.batch_size, summary, elapsed)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
