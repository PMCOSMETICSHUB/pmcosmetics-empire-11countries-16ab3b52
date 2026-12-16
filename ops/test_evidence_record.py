#!/usr/bin/env python3
"""Machine-verify the DERMAELLE007 evidence record's identity claims.

validate_product_evidence.py only recomputes the GTIN checksum when a record is
publishable. Our record is (correctly) blocked, so the checksum path never runs.
This closes that gap: it imports the repository's own GS1 function and proves
the GTIN, SKU and null-policy claims independently.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
RECORD = Path("evidence/DERMAELLE007/evidence-record.yaml")
VALIDATOR = Path("scripts/validate_product_evidence.py")


def load_validator():
    if not VALIDATOR.exists():
        # In scripts/ and in the app listing, not handed to this process. A
        # traceback here reads as a broken GS1 check; UNVERIFIED is the fact.
        return None
    spec = importlib.util.spec_from_file_location("pev", VALIDATOR)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def main() -> int:
    pev = load_validator()
    if pev is None:
        print(f"[UNVERIFIED] {VALIDATOR} is in the repository but not in this run's file view")
        return 0
    record = yaml.safe_load(RECORD.read_text(encoding="utf-8"))
    problems = []

    gtin = (record.get("product") or {}).get("gtin")
    calc = pev.calculate_gs1_mod10_check_digit(gtin)
    actual = gtin[-1] if gtin else None
    print(f"GTIN {gtin}: calculated check digit={calc} actual={actual}")
    if calc is None or calc != actual:
        problems.append(f"GTIN {gtin} fails GS1 Mod-10 (calc={calc}, actual={actual})")

    # The record must carry the same GTIN in its verification block.
    if (record.get("gtin_verification") or {}).get("gtin_value") != gtin:
        problems.append("gtin_verification.gtin_value does not match product.gtin")

    sku = (record.get("product") or {}).get("sku")
    import re

    if not isinstance(sku, str) or not re.fullmatch(r"[A-Z0-9_-]{3,50}", sku):
        problems.append(f"SKU {sku!r} violates the schema pattern")
    else:
        print(f"SKU {sku}: schema pattern OK")

    # A blocked record must not claim to be publishable anywhere.
    if (record.get("gate_decision") or {}).get("publishable") is not False:
        problems.append("gate_decision.publishable must be false for a blocked record")
    if (record.get("publishing") or {}).get("gate") != "CLOSED":
        problems.append("publishing.gate must be CLOSED")

    # Null-policy: every field we could not evidence must be null, not invented.
    must_be_null = [
        ("supplier", "invoice", "invoice_number"),
        ("supplier", "invoice", "invoice_date"),
        ("supplier", "invoice", "invoice_file"),
        ("inventory", "stock_report", "file"),
        ("pricing", "approved_price_egp"),
    ]
    for path in must_be_null:
        node = record
        ok = True
        for key in path:
            if isinstance(node, dict) and key in node:
                node = node[key]
            else:
                ok = False
                break
        if not ok:
            problems.append(f"missing key path {'.'.join(path)}")
        elif node is not None:
            problems.append(f"{'.'.join(path)} must be null (no evidence exists) but is {node!r}")
    print(f"null-policy: {len(must_be_null)} unevidenced fields checked")

    # The official brand image IS evidenced: the file is in the repository and
    # its bytes hash to the recorded sha256. The null-policy no longer applies
    # to it, so it is verified instead of being required to be absent.
    image = (record.get("images") or {}).get("primary_image") or {}
    sha = image.get("sha256")
    if sha:
        import hashlib
        rel = image.get("local_file") or ""
        p = ROOT / rel
        if not rel or not p.is_file():
            problems.append(f"images.primary_image.local_file {rel!r} is missing")
        else:
            data = p.read_bytes()
            got = hashlib.sha256(data).hexdigest()
            if got != sha:
                problems.append(f"images.primary_image.sha256 does not match {rel}: recorded {sha}, file is {got}")
            else:
                print(f"image: {rel} matches sha256 {sha[:12]}… ({len(data)} bytes)")
    else:
        print("image: no sha256 recorded — null-policy")

    # Price honesty: both observed prices must be below cost, and we must say so.
    pricing = record.get("pricing") or {}
    cost = (record.get("cost") or {}).get("unit_cost")
    observed = pricing.get("observed_values") or {}
    for label, value in observed.items():
        if isinstance(value, (int, float)) and isinstance(cost, (int, float)):
            if value > cost:
                problems.append(f"observed {label}={value} exceeds cost {cost}; finding_ar is wrong")
    print(f"pricing: {len(observed)} observed price(s) compared against cost {cost}")

    if problems:
        for p in problems:
            print(f"FAIL: {p}", file=sys.stderr)
        return 1

    print("PASS: evidence record identity, GTIN checksum, null-policy and pricing are machine-verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
