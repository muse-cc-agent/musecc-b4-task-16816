#!/usr/bin/env python3
"""SPDX inventory plus secret and copyleft scan over the repo.

Supports --out-dir so checkpoint and audit runs can write reports to
a scratch directory instead of dirtying the working tree. With no
argument it writes into audit/ as before. A --check run scans only
and writes nothing.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = [
    {"component": "Python", "version": "3.12.7", "spdx": "PSF-2.0",
     "role": "runtime"},
    {"component": "pg8000", "version": "1.31.2", "spdx": "BSD-3-Clause",
     "role": "PostgreSQL driver, direct dependency in requirements.lock"},
    {"component": "redis", "version": "5.2.1", "spdx": "MIT",
     "role": "Redis client, direct dependency in requirements.lock"},
    {"component": "scramp", "version": "1.5.0", "spdx": "BSD-3-Clause",
     "role": "transitive via pg8000"},
    {"component": "asn1crypto", "version": "1.5.1", "spdx": "MIT",
     "role": "transitive via scramp"},
    {"component": "python-dateutil", "version": "2.9.0.post0",
     "spdx": "Apache-2.0 OR BSD-3-Clause", "role": "transitive via pg8000"},
    {"component": "six", "version": "1.16.0", "spdx": "MIT",
     "role": "transitive via python-dateutil"},
    {"component": "PostgreSQL", "version": "16.4", "spdx": "PostgreSQL",
     "role": "database service image postgres:16.4-alpine"},
    {"component": "Redis server", "version": "7.2", "spdx": "BSD-3-Clause",
     "role": "cache service image redis:7.2-alpine"},
    {"component": "SQLite via sqlite3 module", "version": "bundled",
     "spdx": "blessing", "role": "disk backed dedupe index in reference"},
    {"component": "this repository", "version": "3.0.0", "spdx": "MIT",
     "role": "task, reference, tests, audit"},
]
SECRET_RE = re.compile(
    r"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|cph_[A-Za-z0-9_-]{12,}"
    r"|sk-live_[A-Za-z0-9_-]{16,}|BEGIN (?:OPENSSH|RSA|EC|PRIVATE) KEY)")
COPYLEFT_RE = re.compile(r"\b(GPL|AGPL|LGPL)-[0-9]")
SKIP = {"LICENSE_AND_PROVENANCE.md", "run_compliance.py",
        "compliance_scan.txt", "spdx_inventory.json", "SHA256SUMS"}


def scan():
    findings = []
    scanned = 0
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or ".git" in path.parts:
            continue
        if path.name in SKIP or path.suffix in (".pyc",):
            continue
        if "__pycache__" in path.parts:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        scanned += 1
        rel = str(path.relative_to(ROOT))
        if SECRET_RE.search(text):
            findings.append(rel + ": secret shaped string")
        if COPYLEFT_RE.search(text):
            findings.append(rel + ": copyleft license identifier")
    return scanned, findings


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=None,
                        help="directory for spdx_inventory.json and "
                             "compliance_scan.txt (default audit/)")
    parser.add_argument("--check", action="store_true",
                        help="scan only, write nothing")
    args = parser.parse_args(argv)
    scanned, findings = scan()
    lines = ["compliance scan over %d files" % scanned,
             "secret shaped strings: %d"
             % sum("secret" in f for f in findings),
             "copyleft license identifiers: %d"
             % sum("copyleft" in f for f in findings),
             "components: " + ", ".join(
                 "%s %s %s" % (c["component"], c["version"], c["spdx"])
                 for c in INVENTORY)]
    lines += findings or ["result: clean, zero GPL/AGPL/LGPL, zero secrets"]
    if not args.check:
        out_dir = Path(args.out_dir) if args.out_dir else ROOT / "audit"
        if not out_dir.is_absolute():
            out_dir = ROOT / out_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "spdx_inventory.json").write_text(
            json.dumps({"components": INVENTORY,
                        "copyleft_components": [],
                        "application_dependencies":
                            "pg8000 and redis pinned in requirements.lock"},
                       indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (out_dir / "compliance_scan.txt").write_text(
            "\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
