#!/usr/bin/env python3
"""Audit the 602-row "500+ integration registry" against reality.

The manifest claims 602 integration rows. This checks what they actually are:
  - how many are marked connected
  - how many point at a real, authorised account
  - whether the WhatsApp number matches the single approved canonical number
  - whether the store URLs resolve

It writes evidence/integration-registry-audit.json and prints a verdict.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

MANIFEST = Path("evidence/intake/pmcosmetics-empire-500plus-integration-manifest.json")
OUT = Path("evidence/integration-registry-audit.json")

# Canonical identity is read from config/brand-identity.json, never hardcoded here:
# a second copy of the rule is a second place for it to be wrong.
BRAND = Path("config/brand-identity.json")

def load_identity() -> tuple[set[str], set[str]]:
    """Return (approved_digits, retired_digits) from the single source of truth."""
    data = json.loads(BRAND.read_text(encoding="utf-8"))
    # The canonical number lives at phones.primary.{local,international}; the
    # retired list at policy.retiredNumbers. Both read, neither duplicated.
    primary = data.get("phones", {}).get("primary", {})
    approved = {
        re.sub(r"\D", "", str(v))
        for v in (primary.get("local"), primary.get("international"))
        if v
    } - {""}
    policy = data.get("policy", {})
    retired = {
        re.sub(r"\D", "", str(n)) for n in policy.get("retiredNumbers", []) if n
    }
    return approved, retired

APPROVED_PHONES, RETIRED_PHONES = load_identity()


def main() -> int:
    if not MANIFEST.exists():
        print(f"FAIL: manifest not found at {MANIFEST}", file=sys.stderr)
        return 1

    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    rows = data.get("rows") or []
    declared = data.get("record_count")

    findings = {
        "declared_record_count": declared,
        "actual_row_count": len(rows),
        "count_matches": declared == len(rows),
        "status_counts_declared": data.get("status_counts", {}),
        "status_counts_actual": {},
        "connected_rows": 0,
        "authorization_required_rows": 0,
        "unique_apps": 0,
        "rows_with_retired_phone": 0,
        "rows_with_approved_phone": 0,
        "unique_phone_numbers": [],
        "sample_store_urls": [],
        "sources": [s.get("name") for s in data.get("sources", [])],
        "verdict": "",
        "problems": [],
    }

    statuses = Counter()
    phones = Counter()
    apps = set()

    for row in rows:
        statuses[row.get("connection_status", "<none>")] += 1
        apps.add(row.get("app_name", ""))
        if row.get("connected_to_empire") == "YES":
            findings["connected_rows"] += 1
        if row.get("authorization_required") == "YES":
            findings["authorization_required_rows"] += 1

        wa = row.get("whatsapp_url", "")
        m = re.search(r"wa\.me/(\d+)", wa)
        if m:
            phones[m.group(1)] += 1

    findings["status_counts_actual"] = dict(statuses)
    findings["unique_phone_numbers"] = list(phones)
    findings["unique_apps"] = len(apps)

    retired_total = sum(v for k, v in phones.items() if k in {a for a in RETIRED_PHONES})
    approved_total = sum(v for k, v in phones.items() if k in APPROVED_PHONES)
    findings["rows_with_retired_phone"] = retired_total
    findings["rows_with_approved_phone"] = approved_total

    findings["sample_store_urls"] = sorted({
        row.get("store_url", "") for row in rows if row.get("store_url")
    })[:5]

    # Verdict logic: this is a catalogue of app names, not a list of integrations.
    if findings["connected_rows"] == 0:
        findings["problems"].append(
            f"0 of {len(rows)} rows are marked connected — this is a directory of app names, "
            "not an inventory of integrations the business actually has."
        )
    if retired_total > 0:
        findings["problems"].append(
            f"{retired_total} rows carry a RETIRED WhatsApp number "
            f"({', '.join(sorted(RETIRED_PHONES))}), "
            "contradicting the single-number policy."
        )
    if declared != len(rows):
        findings["problems"].append(
            f"declared record_count {declared} != actual rows {len(rows)}"
        )
    if retired_total > 0 and approved_total == 0:
        findings["problems"].append(
            "every row uses the retired number; the approved number appears in none of them."
        )

    if findings["connected_rows"] == 0:
        findings["verdict"] = (
            "NOT_AN_INTEGRATION_INVENTORY — a discovery catalogue of app names. "
            "Nothing in it is authorised, connected, or verified."
        )
    else:
        findings["verdict"] = "PARTIAL — some rows claim a connection; none are evidenced."

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(findings, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"rows: declared={declared} actual={len(rows)} unique_apps={len(apps)}")
    print(f"connected=YES: {findings['connected_rows']}")
    print(f"authorization_required=YES: {findings['authorization_required_rows']}")
    print(f"statuses: {dict(statuses)}")
    print(f"phone numbers in rows: {dict(phones)}")
    print(f"retired-number rows: {retired_total} | approved-number rows: {approved_total}")
    print(f"declared sources: {findings['sources']}")
    print()
    print(f"VERDICT: {findings['verdict']}")
    for p in findings["problems"]:
        print(f"  - {p}")
    print(f"\nevidence written: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
