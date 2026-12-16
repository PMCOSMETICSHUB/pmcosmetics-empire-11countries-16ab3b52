#!/usr/bin/env python3
"""Hash every logo asset in the repository so "one logo" is a measured fact.

Prints the sha256 of every image/SVG that looks like a brand mark, grouped so
that duplicates (same hash) and conflicts (same name, different hash) are
visible.

    python3 ops/logo_audit.py           # report
    python3 ops/logo_audit.py --json    # machine readable
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP = {".git", "node_modules", "dist", "build", "coverage", ".cache"}
SUFFIX = {".svg", ".png", ".jpg", ".jpeg", ".webp", ".ico"}
NAME_HINTS = ("logo", "icon", "brand", "mark", "favicon")


def main() -> int:
    by_hash: dict[str, list[str]] = defaultdict(list)
    by_name: dict[str, set[str]] = defaultdict(set)

    for path in sorted(ROOT.rglob("*")):
        relative = path.relative_to(ROOT)
        if not path.is_file() or path.suffix.lower() not in SUFFIX:
            continue
        if any(part in SKIP for part in relative.parts):
            continue
        lowered = path.name.lower()
        if not any(hint in lowered for hint in NAME_HINTS) and "brand" not in str(relative).lower():
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        by_hash[digest].append(str(relative))
        by_name[lowered].add(digest)

    report = {
        "assets": sum(len(v) for v in by_hash.values()),
        "distinctLogos": len(by_hash),
        "groups": {h[:16]: sorted(v) for h, v in by_hash.items()},
        "sameNameDifferentContent": {
            name: sorted({d[:16] for d in digests})
            for name, digests in by_name.items()
            if len(digests) > 1
        },
    }

    if "--json" in sys.argv:
        print(json.dumps(report, indent=2))
        return 0

    print("PM COSMETICS HUB — logo audit")
    print("-" * 58)
    print(f"assets {report['assets']}   distinct contents {report['distinctLogos']}")
    for digest, paths in sorted(by_hash.items(), key=lambda kv: -len(kv[1])):
        print(f"\n  {digest[:16]}  ({len(paths)} file(s))")
        for p in paths:
            print(f"      {p}")
    if report["sameNameDifferentContent"]:
        print("\nSAME FILENAME, DIFFERENT CONTENT (real conflict)")
        for name, digests in report["sameNameDifferentContent"].items():
            print(f"  {name}: {', '.join(digests)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
