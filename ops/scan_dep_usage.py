#!/usr/bin/env python3
"""Find real (non-archive) code that imports each package we bumped, so we know
which advisories touch runtime code and which are tooling-only.

Writes ops/out/usage-scan.txt.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "ops", "out", "usage-scan.txt")

PACKAGES = ["follow-redirects", "axios", "qs", "body-parser", "multer",
            "ip-address", "zod", "handlebars", "cross-spawn", "express"]
SKIP_DIRS = {".git", "node_modules", "archive", "dist", "build", "_upload", ".devcontainer"}
EXTS = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".py", ".json", ".yml", ".yaml"}

pattern_cache = {}
for pkg in PACKAGES:
    pattern_cache[pkg] = re.compile(
        r"""(?:require\(\s*['"]%s(?:/[^'"]*)?['"]\s*\))"""
        r"""|(?:from\s+['"]%s(?:/[^'"]*)?['"])"""
        r"""|(?:import\s*\(\s*['"]%s(?:/[^'"]*)?['"]\s*\))"""
        r"""|(?:import\s+['"]%s(?:/[^'"]*)?['"])""" % (re.escape(pkg), re.escape(pkg), re.escape(pkg), re.escape(pkg))
    )

hits = {p: [] for p in PACKAGES}
scanned = 0
for dirpath, dirnames, filenames in os.walk(ROOT):
    dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
    for fn in filenames:
        ext = os.path.splitext(fn)[1]
        if ext not in EXTS:
            continue
        full = os.path.join(dirpath, fn)
        rel = os.path.relpath(full, ROOT)
        if rel in ("package-lock.json", "package.json"):
            continue
        try:
            with open(full, encoding="utf-8", errors="ignore") as fh:
                text = fh.read()
        except OSError:
            continue
        scanned += 1
        for pkg, rx in pattern_cache.items():
            if rx.search(text):
                hits[pkg].append(rel)

lines = ["scanned %d files (archive/, dist/, build/, node_modules/ excluded)" % scanned, ""]
for pkg in PACKAGES:
    lines.append("== %s: %d file(s)" % (pkg, len(hits[pkg])))
    for rel in sorted(hits[pkg])[:40]:
        lines.append("   " + rel)
    lines.append("")

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines) + "\n")
sys.exit(0)
