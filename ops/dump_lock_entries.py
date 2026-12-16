#!/usr/bin/env python3
"""Dump exact lockfile entries for a list of packages (version/resolved/integrity)."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(ROOT, "package-lock.json")
OUT = os.path.join(ROOT, "ops", "out", "lock-entries.txt")

WANT = sys.argv[1:] or ["follow-redirects", "axios", "handlebars", "cross-spawn"]

lines = []
with open(LOCK, encoding="utf-8") as fh:
    lock = json.load(fh)
pkgs = lock["packages"]
for path, meta in pkgs.items():
    name = meta.get("name") or path.split("node_modules/")[-1]
    if name in WANT:
        lines.append(path)
        for k in ("version", "resolved", "integrity", "dev", "dependencies"):
            if k in meta:
                lines.append("   %s: %s" % (k, json.dumps(meta[k]) if isinstance(meta[k], dict) else meta[k]))
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines) + "\n")
