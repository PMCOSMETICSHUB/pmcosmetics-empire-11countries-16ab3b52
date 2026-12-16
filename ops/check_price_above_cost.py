#!/usr/bin/env python3
"""Guard: no product may be published at or below its verified unit cost.

This exists because DERMAELLE007 was staged at 239 EGP and drafted at 138 EGP
against a 260 EGP cost — a guaranteed loss on every unit sold. A price below
cost is not a pricing preference, it is a defect.

Reads evidence records declared in evidential YAML/JSON and fails when an
approved price is present but does not clear the unit cost.
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

EVIDENCE_DIR = Path("evidence")
MIN_MARGIN_PERCENT = 0.0


def load_records():
    records = []
    for path in sorted(EVIDENCE_DIR.rglob("*.yaml")) + sorted(EVIDENCE_DIR.rglob("*.yml")):
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (yaml.YAMLError, OSError) as exc:
            print(f"FAIL: cannot read {path}: {exc}", file=sys.stderr)
            raise SystemExit(1)
        if isinstance(data, dict) and "cost" in data and "product" in data:
            records.append((path, data))
    return records


def evaluate(sku, record, path_name, min_margin=MIN_MARGIN_PERCENT):
    """Decide one record. Returns (failures, warnings, checked_count).

    Exposed as a function so the negative test exercises this exact logic
    rather than a copy of it.
    """
    failures = []
    warnings = []
    checked = 0

    cost = record.get("cost") or {}
    unit_cost = cost.get("unit_cost")
    pricing = record.get("pricing") or {}
    approved = pricing.get("approved_price_egp")

    if not isinstance(unit_cost, (int, float)) or isinstance(unit_cost, bool):
        return failures, warnings, 0

    if approved is None:
        observed = pricing.get("observed_values") or {}
        for label, value in observed.items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                checked += 1
                if value <= unit_cost:
                    warnings.append(
                        f"{sku} [{path_name}]: observed {label}={value} is at or below "
                        f"unit cost {unit_cost} -> would lose {unit_cost - value:.2f} per unit "
                        "if published; no approved price yet, record stays blocked"
                    )
        return failures, warnings, checked

    if not isinstance(approved, (int, float)) or isinstance(approved, bool):
        failures.append(f"{sku}: approved_price_egp is not numeric ({approved!r})")
        return failures, warnings, checked

    checked += 1
    if approved <= unit_cost:
        failures.append(
            f"{sku} [{path_name}]: approved price {approved} is at or below "
            f"unit cost {unit_cost} -> loss of {unit_cost - approved:.2f} per unit"
        )
    else:
        margin = (approved - unit_cost) / unit_cost * 100
        if margin < min_margin:
            failures.append(f"{sku}: margin {margin:.1f}% below minimum {min_margin}%")

    return failures, warnings, checked


def main() -> int:
    records = load_records()
    if not records:
        print("SKIP: no product evidence records found under evidence/")
        return 0

    failures = []
    warnings = []
    checked = 0

    for path, record in records:
        sku = (record.get("product") or {}).get("sku", "<unknown>")
        f, w, c = evaluate(sku, record, path.name)
        failures.extend(f)
        warnings.extend(w)
        checked += c
        if c == 0 and not f:
            print(f"SKIP {sku}: no numeric unit_cost or no price recorded")

    for item in warnings:
        print(f"WARN: {item}")

    if failures:
        print("FAIL: price does not clear cost —", file=sys.stderr)
        for item in failures:
            print(f"  - {item}", file=sys.stderr)
        print(
            "\nA price at or below cost is a defect, not a discount. "
            "Record pricing.approved_price_egp above unit cost before publishing.",
            file=sys.stderr,
        )
        return 1

    print(f"PASS: {checked} observed/approved price point(s) checked across {len(records)} record(s); no approved price below cost")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
