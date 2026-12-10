#!/usr/bin/env python3
"""Guard: a recorded unit cost must sit below the verified market ceiling.

Why this exists
---------------
DERMAELLE007 was carried as the one "Publish-Ready" SKU at a recorded cost of
260 EGP. The manufacturer's own store (e-dermaelle.com) sells the same 200ml
gel at 239 EGP, Noon at 219, and two pharmacies at 145. A cost above the
ceiling means there is no price that is at once above cost and competitive:
every sale loses money, and every profitable price is more expensive than the
brand's own storefront.

check_price_above_cost.py cannot catch this. It compares the selling price to
the cost, so it passes as long as nobody approves a price. It says nothing
about whether the cost itself is survivable. That is the gap this closes.

A record answers the question with two optional fields under `cost`:

    market_ceiling_egp: 239
    market_reference:
      verified_at: "2026-11-24"
      observations:
        - channel: "..."
          price_egp: 239

Rules
-----
BR010 COST_EXCEEDS_MARKET_CEILING
    A numeric `cost.market_ceiling_egp` at or below `cost.unit_cost` means no
    viable price exists. For a publish-ready record this FAILS: the SKU cannot
    be sold. For a record that is already blocked it is reported as a WARN,
    because the SKU is not for sale and the build should not go red over stock
    that is deliberately held back. The moment someone marks it publish-ready,
    the same number becomes a hard failure.
BR011 MARKET_CEILING_UNSOURCED
    A ceiling with no dated observation backing it fails. A number nobody
    can trace is the same as a guess.
BR012 MARKET_REFERENCE_WITHOUT_CEILING
    Observations but no ceiling fails: the record collected prices and never
    drew the conclusion.

Records that declare no market data are skipped, not failed, so the guard can
land before every SKU has been researched.
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

EVIDENCE_DIR = Path("evidence")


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


def _num(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_publish_ready(record) -> bool:
    """Same definition the evidence validator uses, so the two cannot disagree."""
    gate = record.get("gate_decision") or {}
    classification = record.get("classification") or {}
    return (
        gate.get("gate_status") == "PUBLISH_READY"
        or gate.get("publishable") is True
        or classification.get("primary_status") == "PUBLISH_READY"
    )


def evaluate(sku, record, path_name):
    """Decide one record. Returns (failures, warnings, checked_count).

    Kept as a function so the negative test drives this exact logic instead of
    a copy that can drift away from it.
    """
    failures = []
    warnings = []
    cost = record.get("cost") or {}
    if not isinstance(cost, dict):
        return failures, warnings, 0

    unit_cost = cost.get("unit_cost")
    ceiling = cost.get("market_ceiling_egp")
    reference = cost.get("market_reference") or {}
    observations = reference.get("observations") or []
    if not isinstance(observations, list):
        observations = []

    has_ceiling = _num(ceiling)
    has_reference = bool(observations) or bool(reference)

    if not has_ceiling and not has_reference:
        return failures, warnings, 0

    if has_reference and not has_ceiling:
        failures.append(
            f"{sku} [{path_name}]: BR012 MARKET_REFERENCE_WITHOUT_CEILING — "
            f"{len(observations)} market observation(s) recorded but no market_ceiling_egp, "
            "so no conclusion was drawn. Add the ceiling or drop the reference."
        )
        return failures, warnings, 1

    # From here the ceiling is numeric.
    if not reference.get("verified_at"):
        failures.append(
            f"{sku} [{path_name}]: BR011 MARKET_CEILING_UNSOURCED — market_ceiling_egp="
            f"{ceiling} has no market_reference.verified_at date, so it cannot be told "
            "apart from a guess."
        )

    priced = [o for o in observations if isinstance(o, dict) and _num(o.get("price_egp"))]
    if not priced:
        failures.append(
            f"{sku} [{path_name}]: BR011 MARKET_CEILING_UNSOURCED — market_ceiling_egp="
            f"{ceiling} is backed by no observation carrying a numeric price_egp."
        )
    else:
        highest = max(o["price_egp"] for o in priced)
        if highest > ceiling:
            failures.append(
                f"{sku} [{path_name}]: BR011 MARKET_CEILING_UNSOURCED — an observation "
                f"prices the product at {highest}, above the declared ceiling {ceiling}. "
                "The ceiling must be at least the highest verified market price."
            )

    if _num(unit_cost) and unit_cost >= ceiling:
        message = (
            f"{sku} [{path_name}]: BR010 COST_EXCEEDS_MARKET_CEILING — unit cost "
            f"{unit_cost} is at or above the verified market ceiling {ceiling}. "
            f"No sale price can be both above cost and at or below the market "
            f"({ceiling}). Either the cost is an entry error or the buy price must be "
            "renegotiated before this SKU is treated as sellable."
        )
        if _is_publish_ready(record):
            failures.append(message)
        else:
            warnings.append(f"{message} (record is blocked, so this is held, not shipped)")

    return failures, warnings, 1


def main() -> int:
    records = load_records()
    if not records:
        print("SKIP: no product evidence records found under evidence/")
        return 0

    failures = []
    warnings = []
    checked = 0
    skipped = []

    for path, record in records:
        sku = (record.get("product") or {}).get("sku", "<unknown>")
        f, w, c = evaluate(sku, record, path.name)
        failures.extend(f)
        warnings.extend(w)
        checked += c
        if c == 0:
            skipped.append(sku)

    for sku in skipped:
        print(f"SKIP {sku}: no market data declared on the record")

    for item in warnings:
        print(f"WARN: {item}")

    if failures:
        print("FAIL: cost is not survivable against the verified market", file=sys.stderr)
        for item in failures:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print(
        f"PASS: {checked} record(s) checked; no publish-ready SKU carries a cost at or "
        "above its verified market ceiling"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
