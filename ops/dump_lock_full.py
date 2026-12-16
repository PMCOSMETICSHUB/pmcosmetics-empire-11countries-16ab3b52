#!/usr/bin/env python3
"""Print the full JSON of one lockfile package entry (for hand-editing safely)."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "ops", "out", "lock-full.txt")
want = sys.argv[1:]
lines = []
with open(os.path.join(ROOT, "package-lock.json"), encoding="utf-8") as fh:
    lock = json.load(fh)
for path in want:
    lines.append("### %s" % path)
    lines.append(json.dumps(lock["packages"].get(path, "MISSING"), indent=2, ensure_ascii=False))
lines.append("### uglify-js present: %s" % ("node_modules/uglify-js" in lock["packages"]))
lines.append("### shebang-command present: %s" % ("node_modules/shebang-command" in lock["packages"]))
lines.append("### top-level keys: %s" % ", ".join(sorted(lock.keys())))
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines) + "\n")
