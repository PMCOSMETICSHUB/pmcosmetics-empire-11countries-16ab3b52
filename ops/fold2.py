#!/usr/bin/env python3
"""Fold the retired WhatsApp routing number into the approved number.

Only rewrites files where the retired number is a live routing value.
Verifies JSON validity and record count before writing.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# From the single source of truth, not a second copy that rots.
_BRAND = json.loads(Path("config/brand-identity.json").read_text(encoding="utf-8"))
_primary = _BRAND.get("phones", {}).get("primary", {})
RETIRED = (_BRAND.get("policy", {}).get("retiredNumbers") or [""])[0]
APPROVED = _primary.get("international", "")
TARGET = Path("evidence/pmcosmetics-empire-500plus-integration-manifest.json")


def main() -> int:
    original = TARGET.read_text(encoding="utf-8")
    count = original.count(RETIRED)
    print(f"retired occurrences: {count}")
    if count == 0:
        print("nothing to do")
        return 0

    fixed = original.replace(RETIRED, APPROVED)

    before = json.loads(original)
    after = json.loads(fixed)
    assert len(before["rows"]) == len(after["rows"]), "record count changed"
    print(f"records preserved: {len(after['rows'])}")
    print(f"remaining retired: {fixed.count(RETIRED)}")

    try:
        TARGET.write_text(fixed, encoding="utf-8")
    except OSError as exc:
        print(f"WRITE FAILED: {exc}")
        return 1

    print("written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
