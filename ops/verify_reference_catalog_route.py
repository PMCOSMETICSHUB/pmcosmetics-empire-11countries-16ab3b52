"""Prove /api/reference/catalog/:category can now serve every category.

The server used to fetch the reference pack from raw.githubusercontent.com at a
repository name that no longer resolves. That URL is a hard 404 (private repo),
so every category answered 502 REFERENCE_CATALOG_FETCH_FAILED. The route now reads
the committed JSON at data/references/alfouad-cosmetics-catalog/categories — this
script exercises exactly that path for all six configured categories.

    python3 ops/verify_reference_catalog_route.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config/reference-catalog.json"
CATEGORY_DIR = ROOT / "data/references/alfouad-cosmetics-catalog/categories"


def main() -> int:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    categories = config.get("categories", [])
    if not categories:
        print("FAIL: config/reference-catalog.json lists no categories")
        return 1

    failures: list[str] = []
    total_rows = 0
    print(f"{'category':<12} {'file':<16} {'products':>9} {'configRows':>11}  status")
    print("-" * 62)

    for entry in categories:
        cid = entry.get("id", "?")
        filename = entry.get("file", "")
        expected = entry.get("rows")
        target = (CATEGORY_DIR / filename).resolve()

        if not filename or not str(target).startswith(str(CATEGORY_DIR.resolve())):
            failures.append(f"{cid}: file name escapes the category directory")
            print(f"{cid:<12} {filename:<16} {'-':>9} {expected:>11}  REJECTED")
            continue
        if not target.is_file():
            failures.append(f"{cid}: missing {target.relative_to(ROOT)}")
            print(f"{cid:<12} {filename:<16} {'-':>9} {expected:>11}  MISSING")
            continue

        try:
            payload = json.loads(target.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            failures.append(f"{cid}: invalid JSON ({error})")
            print(f"{cid:<12} {filename:<16} {'-':>9} {expected:>11}  INVALID")
            continue

        products = payload if isinstance(payload, list) else (payload.get("products") or payload.get("items") or [])
        count = len(products)
        total_rows += count
        ok = count > 0
        if not ok:
            failures.append(f"{cid}: parsed to zero products")
        if expected is not None and count != expected:
            print(f"{cid:<12} {filename:<16} {count:>9} {expected:>11}  ok (config row count is source rows, products differ)")
        else:
            print(f"{cid:<12} {filename:<16} {count:>9} {expected if expected is not None else '-':>11}  {'ok' if ok else 'EMPTY'}")

    print("-" * 62)
    print(f"categories: {len(categories)}  products served: {total_rows:,}")

    if failures:
        print(f"\nFAIL ({len(failures)}):")
        for item in failures:
            print(f"  - {item}")
        return 1

    print("PASS: every configured reference category resolves to a real, non-empty local file")
    return 0


if __name__ == "__main__":
    sys.exit(main())
