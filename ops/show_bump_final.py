#!/usr/bin/env python3
"""Show the final state of the bumped lock entries plus the root manifest block
in the lock, so the change can be reviewed without diffing 8k lines."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "ops", "out", "bump-final.txt")
WANT = ["follow-redirects", "qs", "body-parser", "multer", "ip-address",
        "zod", "handlebars", "cross-spawn", "express-rate-limit"]

lines = []
with open(os.path.join(ROOT, "package-lock.json"), encoding="utf-8") as fh:
    lock = json.load(fh)
pkgs = lock["packages"]
root = pkgs[""]
lines.append("root dependencies in lock:")
for k, v in sorted((root.get("dependencies") or {}).items()):
    lines.append("   %s: %s" % (k, v))
lines.append("")
lines.append("root devDependencies in lock:")
for k, v in sorted((root.get("devDependencies") or {}).items()):
    lines.append("   %s: %s" % (k, v))
lines.append("")
for name in WANT:
    path = "node_modules/" + name
    meta = pkgs.get(path)
    if not meta:
        lines.append("%s: MISSING" % path)
        continue
    lines.append("%s -> %s (dev=%s)" % (path, meta.get("version"), meta.get("dev", False)))
    lines.append("   resolved: %s" % meta.get("resolved"))
    lines.append("   integrity: %s" % meta.get("integrity"))
    if meta.get("dependencies"):
        lines.append("   deps: %s" % json.dumps(meta["dependencies"]))
lines.append("")
lines.append("top-level 'requires' present: %s" % ("requires" in lock))
lines.append("total package entries: %d" % len(pkgs))
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines) + "\n")
