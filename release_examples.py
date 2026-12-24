"""Exercise the release notes with lake env python release_examples.py.
For the 0.1.0 comparison copy this script and AuditCases.lean to the old
checkout, rebuild AuditCases, then run the script with --baseline.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess

EXE = Path(".lake/build/bin/lean-audit" + (".exe" if os.name == "nt" else "")).resolve()
EXPECT = ("--expect", "AuditCases.requested", "--strict")
CASES = [
    ("narrowed", ("--strict",), "CLAIM_UNCHECKED"),
    ("carried", EXPECT, "PREDICATE_ALWAYS_TRUE"),
    ("emptyGuard", (), "EMPTY_DOMAIN PREDICATE_ALWAYS_FALSE"),
    ("noMembers", (), "EMPTY_DOMAIN"),
    ("conflicting", (), "CONTRADICTORY_GUARDS"),
    ("conflictReverse", (), "CONTRADICTORY_GUARDS"),
    ("assigned", (), "REFLEXIVE_PREDICATE"),
    ("appliedTwice", (), "TRIVIAL_CONCLUSION"),
    ("automatic", (), "TRIVIAL_CONCLUSION"),
    ("derived", EXPECT, ""),
    ("legit", (), ""),
]


def run(baseline):
    rows = []
    for name, options, expected in CASES:
        args = ["check", "AuditCases", "AuditCases." + name, "--json", *options]
        proc = subprocess.run([EXE, *args], capture_output=True, encoding="utf-8", timeout=120)
        if proc.returncode not in (0, 1):
            raise RuntimeError((name, proc.stderr))
        report = json.loads(proc.stdout)
        flags = sorted({f["code"] for f in report["findings"] if f["severity"] != "info"})
        print(name, report["status"], flags, flush=True)
        wanted = [] if baseline else sorted(expected.split())
        status = ("BLOCK" if "--strict" in options else "REVIEW") if wanted else "NO_FLAGS"
        if flags != wanted or report["status"] != status or proc.returncode != int(status == "BLOCK"):
            raise AssertionError((name, status, wanted, report["status"], flags))
        rows.append(dict(name=name, args=args, status=status, codes=flags, lean=report.get("leanVersion")))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()
    rows = run(args.baseline)
    if args.json_out:
        args.json_out.write_text(json.dumps(rows, indent=2), encoding="utf-8")
