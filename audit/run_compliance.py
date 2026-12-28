#!/usr/bin/env python3
"""SPDX inventory plus secret and copyleft scan over the repo."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = [
    {"component": "Python", "version": "3.12.7", "spdx": "PSF-2.0",
     "role": "runtime, standard library only in app"},
    {"component": "pytest", "version": "8.3.4", "spdx": "MIT",
     "role": "test runner in verify image only"},
    {"component": "SQLite via sqlite3 module", "version": "bundled",
     "spdx": "blessing", "role": "disk backed dedupe index in reference"},
    {"component": "this repository", "version": "1.0", "spdx": "MIT",
     "role": "task, reference, tests, audit"},
]
SECRET_RE = re.compile(
    r"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|cph_[A-Za-z0-9_-]{12,}"
    r"|sk-live_[A-Za-z0-9_-]{16,}|BEGIN (?:OPENSSH|RSA|EC|PRIVATE) KEY)")
COPYLEFT_RE = re.compile(r"\b(GPL|AGPL|LGPL|MPL)-[0-9]")
SKIP = {"LICENSE_AND_PROVENANCE.md", "run_compliance.py",
        "compliance_scan.txt", "spdx_inventory.json", "SHA256SUMS"}


def main():
    findings = []
    scanned = 0
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or ".git" in path.parts:
            continue
        if path.name in SKIP or path.suffix in (".pyc",):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        scanned += 1
        rel = str(path.relative_to(ROOT))
        if SECRET_RE.search(text):
            findings.append(rel + ": secret shaped string")
        if COPYLEFT_RE.search(text):
            findings.append(rel + ": copyleft license identifier")
    (ROOT / "audit/spdx_inventory.json").write_text(
        json.dumps({"components": INVENTORY,
                    "copyleft_components": [],
                    "application_dependencies": "python standard library only"},
                   indent=2, sort_keys=True) + "\n", encoding="utf-8")
    lines = ["compliance scan over %d files" % scanned,
             "secret shaped strings: %d" % sum("secret" in f for f in findings),
             "copyleft license identifiers: %d" % sum("copyleft" in f for f in findings),
             "components: " + ", ".join(
                 "%s %s %s" % (c["component"], c["version"], c["spdx"])
                 for c in INVENTORY)]
    lines += findings or ["result: clean, zero GPL/AGPL/LGPL/MPL, zero secrets"]
    (ROOT / "audit/compliance_scan.txt").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
