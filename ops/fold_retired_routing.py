#!/usr/bin/env python3
"""Fold the retired WhatsApp number into the single approved number.

Targets only files where the number is a live routing value (evidence manifests
and published surfaces), never the policy file that must keep the old numbers,
and never an audit record of what was observed on a platform.

Prints a per-file count and leaves everything else byte-identical.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# From the single source of truth, not a second copy that rots.
_BRAND = json.loads(
    (Path(__file__).resolve().parent.parent / "config" / "brand-identity.json").read_text(
        encoding="utf-8"
    )
)
_primary = _BRAND.get("phones", {}).get("primary", {})
_retired = _BRAND.get("policy", {}).get("retiredNumbers") or [""]
RETIRED_DISPLAY = _retired[0]
RETIRED_INTL = ("20" + _retired[0].lstrip("0")) if _retired[0] else ""
APPROVED_DISPLAY = _primary.get("local", "")
APPROVED_INTL = _primary.get("international", "")

# Routing values that must point at the approved number.
ROUTING = [
    f"https://wa.me/{RETIRED_INTL}",
    f"wa.me/{RETIRED_INTL}",
    f"wa.me/c/{RETIRED_INTL}",
    RETIRED_INTL,
]

TARGETS = [
    "evidence/pmcosmetics-empire-500plus-integration-manifest.json",
]


def main() -> int:
    dry = "--apply" not in sys.argv
    total = 0

    for rel in TARGETS:
        path = Path(rel)
        if not path.exists():
            print(f"SKIP {rel}: not found")
            continue

        original = path.read_text(encoding="utf-8")
        fixed = original
        for token in ROUTING:
            replacement = token.replace(RETIRED_INTL, APPROVED_INTL)
            fixed = fixed.replace(token, replacement)

        replaced = original.count(RETIRED_INTL) - fixed.count(RETIRED_INTL)
        if replaced == 0:
            print(f"OK   {rel}: nothing to change")
            continue

        # The file must still be valid JSON and keep every record.
        try:
            before = json.loads(original)
            after = json.loads(fixed)
        except json.JSONDecodeError as exc:
            print(f"ABORT {rel}: not valid JSON ({exc})")
            return 1

        if isinstance(before, dict) and "rows" in before:
            if len(before["rows"]) != len(after["rows"]):
                print(f"ABORT {rel}: record count would change")
                return 1
            print(f"     {rel}: {len(after['rows'])} records preserved")

        if after.count if False else False:
            pass
        if RETIRED_INTL in fixed:
            print(f"WARN {rel}: {fixed.count(RETIRED_INTL)} retired number(s) remain")

        print(f"{'WOULD' if dry else 'FIXED'} {rel}: {replaced} value(s) -> {APPROVED_INTL}")
        total += replaced

        if not dry:
            path.write_text(fixed, encoding="utf-8")

    print(f"\ntotal routing values {'to fix' if dry else 'fixed'}: {total}")
    if dry:
        print("re-run with --apply to write")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
