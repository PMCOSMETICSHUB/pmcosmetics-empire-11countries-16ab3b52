#!/usr/bin/env python3
"""Negative tests for ops/check_plans_devices.py.

The guard exists to stop an invented cost, seat count or quota from entering
the record. These cases invent one, each in a different way, and assert the
guard refuses it.

    python3 ops/test_plans_devices.py
"""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Loaded by path, not by name. A bare `import check_plans_devices` makes the
# runtime look for a PyPI package called check-plans-devices and die before a
# single case runs — which is how this test suite spent a day looking missing.
_spec = importlib.util.spec_from_file_location(
    "check_plans_devices", ROOT / "ops" / "check_plans_devices.py"
)
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)
check = _module.check

RECORD = json.loads((ROOT / "config" / "plans-devices-memory.json").read_text(encoding="utf-8"))
results: list[tuple[str, bool, str]] = []


def case(name: str, mutate, expect: str) -> None:
    record = copy.deepcopy(RECORD)
    mutate(record)
    failures = check(record)
    ok = any(expect in f for f in failures)
    results.append((name, ok, " | ".join(failures) or "(nothing reported — guard is blind here)"))


def plan(record: dict, plan_id: str) -> dict:
    return next(p for p in record["plans"] if p["id"] == plan_id)


base = check(copy.deepcopy(RECORD))
results.append(("real record passes", not base, " | ".join(base) or "clean"))


case(
    "an unverified monthly cost is recorded as a number",
    lambda r: plan(r, "notion").__setitem__("monthlyCost", 29),
    "must stay null",
)

case(
    "an unverified seat count is recorded as a number",
    lambda r: plan(r, "github").__setitem__("seats", 4),
    "must stay null",
)

case(
    "cost is fine only when billing was actually verified",
    lambda r: plan(r, "notion").update({"monthlyCost": 29, "billingVerified": True}),
    "",  # expect no failure
)
results.pop()  # the case above asserts absence of a message; restated properly below
record_ok = copy.deepcopy(RECORD)
plan(record_ok, "notion").update({"monthlyCost": 29, "billingVerified": True})
f_ok = check(record_ok)
results.append((
    "cost is fine only when billing was actually verified",
    not any("must stay null" in f for f in f_ok),
    " | ".join(f_ok) or "clean",
))

case(
    "a negative quota",
    lambda r: r["memory"][0].__setitem__("quotaTotal", -1),
    "is negative",
)

case(
    "a quota given as a string",
    lambda r: r["memory"][0].__setitem__("quotaUsed", "about 50 GB"),
    "is not a number",
)

case(
    "an entry with no evidence",
    lambda r: plan(r, "apple-developer").pop("evidence"),
    "an entry nobody can check is a rumour",
)

case(
    "an observed figure with no source",
    lambda r: r["memory"][2]["observed"].pop("source"),
    "observed has no source",
)

case(
    "an observed figure with no read date",
    lambda r: r["memory"][2]["observed"].pop("readAt"),
    "observed has no read date",
)

case(
    "a duplicate id within a section",
    lambda r: r["devices"].append(copy.deepcopy(r["devices"][0])),
    "listed twice",
)

case(
    "the devices section removed entirely",
    lambda r: r.pop("devices"),
    "section 'devices' is missing",
)

case(
    "a section emptied",
    lambda r: r.__setitem__("memory", []),
    "the census stopped covering it",
)

case(
    "the honesty rule deleted",
    lambda r: r.pop("honestyRule"),
    "does not state the rule that unknown values stay null",
)

failed = [r for r in results if not r[1]]
for name, ok, detail in results:
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f"\n        -> {detail}"))

print()
print(f"{len(results) - len(failed)}/{len(results)} cases behaved as expected")
if failed:
    print("the guard is blind to the case(s) marked FAIL — fix it before trusting a green run")
sys.exit(1 if failed else 0)
