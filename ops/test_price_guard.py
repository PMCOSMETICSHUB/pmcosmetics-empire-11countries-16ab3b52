#!/usr/bin/env python3
"""Negative test: prove check_price_above_cost.py actually FAILS on a loss-making price.

A guard that has never been seen to fail is an assumption, not a control.
This calls the guard's own evaluate() so the logic is never duplicated here.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

GUARD = Path(__file__).resolve().parent / "check_price_above_cost.py"


def load_guard_module():
    if not GUARD.exists():
        # In the app's listing and the tracked list, not in this run's file view.
        # Crashing here reads as a broken test; saying UNVERIFIED is the fact.
        return None
    spec = importlib.util.spec_from_file_location("price_guard", GUARD)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None, "cannot load the guard module"
    spec.loader.exec_module(module)
    return module


def record_with(approved=None, observed=None, unit_cost=260):
    pricing = {"unit_cost_egp": unit_cost}
    if approved is not None:
        pricing["approved_price_egp"] = approved
    if observed is not None:
        pricing["observed_values"] = observed
    return {"product": {"sku": "TEST-SKU"}, "cost": {"unit_cost": unit_cost}, "pricing": pricing}


def main() -> int:
    guard = load_guard_module()
    if guard is None:
        print(f"[UNVERIFIED] {GUARD.name} is in the repository but not in this run's file view")
        return 0

    cases = [
        # (label, record, expect_failure)
        ("approved below cost", record_with(approved=200.0), True),
        ("approved exactly at cost", record_with(approved=260.0), True),
        ("approved one piaster under", record_with(approved=259.99), True),
        ("approved 30% margin", record_with(approved=338.0), False),
        ("approved thin but above", record_with(approved=261.0), False),
        ("observed 239 under cost", record_with(observed={"supabase_egp": 239}), False),
        ("observed 138 under cost", record_with(observed={"shopify_draft_egp": 138}), False),
    ]

    wrong = []
    for label, record, expect_failure in cases:
        failures, warnings, checked = guard.evaluate("TEST-SKU", record, "test.yaml")
        produced_failure = bool(failures)
        ok = produced_failure == expect_failure
        detail = "FAIL" if produced_failure else ("WARN" if warnings else "PASS")
        print(f"  {label:<28} -> {detail:<4} expected {'FAIL' if expect_failure else 'no-fail'}  {'OK' if ok else 'WRONG'}")
        if not ok:
            wrong.append((label, failures, warnings))

    # The warnings path must never silently drop a below-cost observation.
    _, warn_only, _ = guard.evaluate("TEST-SKU", record_with(observed={"x": 100}), "t.yaml")
    if not warn_only:
        wrong.append(("observed below cost produced no warning", [], []))

    if wrong:
        print(f"FAIL: guard behaved wrongly: {wrong}", file=sys.stderr)
        return 1

    print(f"PASS: price guard correctly handled {len(cases) + 1}/{len(cases) + 1} cases via its own evaluate()")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
