#!/usr/bin/env python3
"""ARAKS Cycle 5B offline release: read-only source manifest verification.

Every file shipped inside the clean ZIP is tracked, except the manifest itself.
User-created .venv/cache/runtime_evidence files are ignored. No source modified.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MANIFEST_FILE = "SHA256_MANIFEST.json"
SKIP_DIRS = {".venv", ".venv-r39", ".pytest_cache", "__pycache__", ".git", "runtime_evidence"}

def shipped_paths():
    for p in ROOT.rglob("*"):
        if not p.is_file() or p.name.endswith((".pyc", ".pyo")):
            continue
        r = p.relative_to(ROOT)
        if any(part in SKIP_DIRS for part in r.parts[:-1]):
            continue
        if r.as_posix() == MANIFEST_FILE:
            continue
        yield r.as_posix()

def main():
    m = json.loads((ROOT / MANIFEST_FILE).read_text(encoding="utf-8"))
    expected = m["files"]
    present = set(shipped_paths())
    errors = []
    for rel in sorted(expected):
        p = ROOT / rel
        if not p.is_file():
            errors.append((rel, "missing"))
            continue
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        n = p.stat().st_size
        if n != expected[rel]["bytes"] or h != expected[rel]["sha256"]:
            errors.append((rel, "byte/SHA-256 mismatch"))
    untracked = sorted(present - set(expected))
    missing = sorted(set(expected) - present)
    for rel in missing:
        errors.append((rel, "missing from release"))
    for rel in untracked:
        errors.append((rel, "untracked file (manifest coverage gap)"))
    for rel, reason in errors:
        print("FAIL", rel, reason)
    print("ARAKS Cycle 5B source coverage:", len(expected), "tracked /",len(present),"present")
    if errors:
        print("FAIL:",len(errors),"integrity/coverage discrepancies")
        return 1
    print("PASS: ALL",len(expected),"shipped files match (excluding the self-referential manifest)")
    print("CP20:", expected["engine/CP20_M2_POST_REENTRY_CANDIDATE.py"]["sha256"])
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
