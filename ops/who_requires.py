#!/usr/bin/env python3
"""Show which packages require a given package, per the lockfile."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "ops", "out", "who-requires.txt")
want = sys.argv[1:]
lines = []
with open(os.path.join(ROOT, "package-lock.json"), encoding="utf-8") as fh:
    pkgs = json.load(fh)["packages"]
for target in want:
    lines.append("== who requires %s" % target)
    for path, meta in pkgs.items():
        deps = {}
        for k in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
            deps.update(meta.get(k) or {})
        if target in deps:
            lines.append("   %s -> %s (dev=%s)" % (path or "<root>", deps[target], meta.get("dev", False)))
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines) + "\n")
