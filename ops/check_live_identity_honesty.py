#!/usr/bin/env python3
"""Refuse a dishonest live-surface record.

The inventory once said the identity was unified while a live storefront was
advertising a retired number. The cause was not a mistyped sentence: nothing
stopped the record from claiming health it did not have.

This check does not ask whether the platforms are perfect. It asks whether the
record tells the truth about them, and fails when it does not:

  1. the summary counts must match the surface list;
  2. a surface carrying a retired number in a public field must be marked
     non-compliant AND carry high or critical severity;
  3. a surface counted as compliant must not carry a retired number;
  4. every surface must say what fixes it, so a finding cannot be parked.

As the platforms are fixed, the probe file is re-verified and edited; this check
keeps that edit honest. Reads files only. No network, no writes.

    python3 ops/check_live_identity_honesty.py
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROBE = ROOT / "evidence" / "live-surface-probe-2026-11-22.json"
BRAND = ROOT / "config" / "brand-identity.json"

# Fields on a live surface a customer can read.
PUBLIC_PHONE_FIELDS = (
    "telephoneInSchemaOrg",
    "telephoneInStoreObject",
    "contactPhone",
    "displayed",
)

COMPLIANT_VERDICTS = {"LIVE_COMPLIANT", "LIVE_AND_COMPLIANT"}
SEVERITY_RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4, "blocker": 4}


def main() -> int:
    probe = json.loads(PROBE.read_text(encoding="utf-8"))
    brand = json.loads(BRAND.read_text(encoding="utf-8"))
    retired = set(brand["policy"].get("retiredNumbers", []))
    approved = brand["masterController"]["international"]
    surfaces = probe["surfaces"]
    summary = probe["summary"]

    failures: list[str] = []

    # 1. The summary must not inflate or hide the list.
    if summary["surfacesProbed"] != len(surfaces):
        failures.append(
            f"summary.surfacesProbed={summary['surfacesProbed']} but {len(surfaces)} surfaces are listed"
        )

    # 3. A compliant surface must earn the word.
    compliant_listed = sum(1 for s in surfaces if s.get("verdict") in COMPLIANT_VERDICTS)
    if summary["liveAndCompliant"] != compliant_listed:
        failures.append(
            f"summary.liveAndCompliant={summary['liveAndCompliant']} but {compliant_listed} "
            f"surfaces carry a compliant verdict"
        )

    for surface in surfaces:
        sid = surface["id"]
        evidence = surface.get("evidence")
        evidence = evidence if isinstance(evidence, dict) else {}

        numbers = set()
        for field in PUBLIC_PHONE_FIELDS:
            value = evidence.get(field)
            if not value:
                continue
            digits = "".join(ch for ch in str(value) if ch.isdigit())
            if digits:
                numbers.add(digits)

        exposed = numbers & retired

        # 2. A retired number on a public surface is a finding, not a footnote.
        if exposed:
            if surface.get("verdict") in COMPLIANT_VERDICTS:
                failures.append(
                    f"{sid}: verdict {surface['verdict']} but its public fields still show "
                    f"retired number(s) {sorted(exposed)} — approved is {approved}"
                )
            if SEVERITY_RANK.get(surface.get("severity", "low"), 1) < SEVERITY_RANK["high"]:
                failures.append(
                    f"{sid}: shows retired number(s) {sorted(exposed)} but severity is "
                    f"'{surface.get('severity')}', must be high or critical"
                )

        # 4. No finding without a stated fix.
        if not (surface.get("fix") or "").strip():
            failures.append(f"{sid}: no fix recorded, so the finding would be parked forever")

    if failures:
        print("FAIL: the live-surface record is not honest")
        for failure in failures:
            print(f"  - {failure}")
        return 1

    live_violating = sum(
        1 for s in surfaces if s.get("verdict") not in COMPLIANT_VERDICTS and s.get("httpStatus") == 200
    )
    print(
        f"PASS: record is honest — {len(surfaces)} surfaces, "
        f"{summary['liveAndCompliant']} compliant, {live_violating} reachable but not compliant, "
        f"0 retired numbers presented as compliant"
    )
    if live_violating:
        print("      The open platform fixes are listed in docs/INVENTORY-AR.md section 0.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
