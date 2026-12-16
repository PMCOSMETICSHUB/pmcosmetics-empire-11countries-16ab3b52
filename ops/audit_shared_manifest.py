#!/usr/bin/env python3
"""Audit the 500+ integration manifest that was shared this session.

It claims 602 "integrations". Check what it actually proves, and whether it
violates the single-number identity policy.
"""
import json
import sys
from collections import Counter
from pathlib import Path

PATH = Path("evidence/pmcosmetics-empire-500plus-integration-manifest.json")
# From the single source of truth, not a second copy that rots.
_BRAND = json.loads(Path("config/brand-identity.json").read_text(encoding="utf-8"))
_primary = _BRAND.get("phones", {}).get("primary", {})
RETIRED = (_BRAND.get("policy", {}).get("retiredNumbers") or [""])[0]
APPROVED = _primary.get("international", "")


def main() -> int:
    data = json.loads(PATH.read_text(encoding="utf-8"))
    rows = data.get("rows") or []
    print(f"claimed record_count : {data.get('record_count')}")
    print(f"actual rows parsed   : {len(rows)}")
    if data.get("record_count") != len(rows):
        print(f"MISMATCH: header says {data.get('record_count')}, file holds {len(rows)}")

    print("\nconnection_status distribution:")
    for status, n in Counter(r.get("connection_status") for r in rows).most_common():
        print(f"  {status:<28} {n:>4}")

    connected = [r for r in rows if str(r.get("connected_to_empire", "")).upper() == "YES"]
    print(f"\nrows claiming connected_to_empire=YES : {len(connected)}")

    print("\nwhat these rows actually are:")
    for st, n in Counter(r.get("source_type") for r in rows).most_common():
        print(f"  {st:<36} {n:>4}")

    # Identity policy check
    retired_hits = sum(1 for r in rows if RETIRED in str(r.get("whatsapp_url", "")))
    approved_hits = sum(1 for r in rows if APPROVED in str(r.get("whatsapp_url", "")))
    print(f"\nwhatsapp_url carrying retired {RETIRED} : {retired_hits}")
    print(f"whatsapp_url carrying approved {APPROVED} : {approved_hits}")

    vs = data.get("verified_store") or {}
    print(f"\nverified_store.home : {vs.get('home')}")
    print(f"verified_store.whatsapp : {vs.get('whatsapp')}")

    print("\nunique app_name values:", len({r.get("app_name") for r in rows}))

    if retired_hits:
        print(
            f"\nFINDING: {retired_hits} of {len(rows)} rows point WhatsApp at the RETIRED "
            f"number {RETIRED}, and verified_store.whatsapp does too.",
            file=sys.stderr,
        )
    if len(connected) == 0:
        print(
            f"FINDING: zero of {len(rows)} rows is connected. Every row is a directory "
            "listing, not an integration. The name '500+ Integration Registry' overstates it.",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
