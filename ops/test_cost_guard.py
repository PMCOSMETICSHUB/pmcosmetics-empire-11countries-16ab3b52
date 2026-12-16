#!/usr/bin/env python3
"""Negative test: prove check_cost_below_market.py fails on an unsurvivable cost.

A guard never seen to fail is an assumption. This drives the guard's own
evaluate() so the logic is never duplicated here. The DERMAELLE007 case is
included verbatim: cost 260 against a 239 ceiling must FAIL once publish-ready.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

GUARD = Path(__file__).resolve().parent / "check_cost_below_market.py"


def load_guard():
    spec = importlib.util.spec_from_file_location("cost_guard", GUARD)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None, "cannot load the guard module"
    spec.loader.exec_module(module)
    return module


def rec(unit_cost=260, ceiling=None, observations=None, verified_at="2026-11-24", ready=True):
    cost = {"unit_cost": unit_cost, "currency": "EGP"}
    if ceiling is not None:
        cost["market_ceiling_egp"] = ceiling
    if observations is not None or ceiling is not None:
        ref = {"observations": observations or []}
        if verified_at is not None:
            ref["verified_at"] = verified_at
        cost["market_reference"] = ref
    gate = (
        {"publishable": True, "gate_status": "PUBLISH_READY"}
        if ready
        else {"publishable": False, "gate_status": "BLOCKED_PENDING_EVIDENCE"}
    )
    return {"product": {"sku": "TEST-SKU"}, "cost": cost, "gate_decision": gate}


def obs(price):
    return {"channel": "ch", "price_egp": price}


def main() -> int:
    guard = load_guard()
    # (label, record, expect_failure)
    cases = [
        ("REAL: ready, cost 260 vs 239", rec(260, 239, [obs(239)]), True),
        ("ready, cost exactly at ceiling", rec(239, 239, [obs(239)]), True),
        ("ready, cost above by 1", rec(240, 239, [obs(239)]), True),
        ("ready, cost comfortably below", rec(145, 239, [obs(239), obs(219), obs(145)]), False),
        ("ready, cost a piaster below", rec(238.99, 239, [obs(239)]), False),
        ("ready, ceiling undated", rec(145, 239, [obs(239)], verified_at=None), True),
        ("ready, no observations", rec(145, 239, []), True),
        ("ready, observation above ceiling", rec(145, 200, [obs(239)]), True),
        ("ready, observations but no ceiling", rec(145, None, [obs(239)]), True),
        ("no market data at all", {"product": {"sku": "X"}, "cost": {"unit_cost": 260}}, False),
    ]

    wrong = []
    for label, record, expect_failure in cases:
        failures, _warn, _checked = guard.evaluate("TEST-SKU", record, "test.yaml")
        got = bool(failures)
        ok = got == expect_failure
        print(
            f"  {label:<32} -> {'FAIL' if got else 'pass':<4} "
            f"expected {'FAIL' if expect_failure else 'pass':<4} {'OK' if ok else 'WRONG'}"
        )
        if not ok:
            wrong.append((label, failures))

    # The blocked case must WARN, not fail: a held SKU must not turn the build red,
    # and must not silently read as healthy either.
    blocked_fail, blocked_warn, _ = guard.evaluate("TEST-SKU", rec(260, 239, [obs(239)], ready=False), "t")
    if blocked_fail:
        wrong.append(("blocked record failed the build", blocked_fail))
    if not blocked_warn:
        wrong.append(("blocked cost-above-ceiling produced no warning", []))

    # The skip path must report zero checks, not a silent pass disguised as a check.
    _, _, skipped = guard.evaluate("X", {"product": {"sku": "X"}, "cost": {"unit_cost": 260}}, "t")
    if skipped != 0:
        wrong.append(("skip path reported a check", []))

    if wrong:
        print(f"\nFAIL: guard behaved wrongly: {wrong}", file=sys.stderr)
        return 1
    print(f"\nPASS: cost-vs-market guard correctly handled {len(cases) + 2}/{len(cases) + 2} cases")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
