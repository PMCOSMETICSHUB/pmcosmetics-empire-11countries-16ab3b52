#!/usr/bin/env python3
"""Test `ops/check_plans_devices.py`, the guard `npm run check:plans` calls.

The record this guard protects is the one place the estate admits it does not know
a plan's price, a device's model or a storage quota. If the guard stops noticing an
invented figure, the record starts looking complete — which is the exact failure
`config/plans-devices-memory.json` exists to prevent.

    python3 ops/test_plans_devices.py
"""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUARD = ROOT / "ops" / "check_plans_devices.py"
RECORD = ROOT / "config" / "plans-devices-memory.json"
OBSERVATION = ROOT / "config" / "estate-observation-2026-12-08.json"


def load_guard():
    if not GUARD.is_file():
        raise SystemExit("FAIL: ops/check_plans_devices.py is missing — the record "
                         "cannot be checked by a file that is not there")
    spec = importlib.util.spec_from_file_location("check_plans_devices", GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    if not RECORD.is_file():
        print("FAIL: config/plans-devices-memory.json is missing")
        return 1
    guard = load_guard()
    record = json.loads(RECORD.read_text(encoding="utf-8"))
    unreadable = guard.unreadable_observed()
    if unreadable is None:
        print("FAIL: config/estate-observation-2026-12-08.json is missing — the blocked "
              "count has nothing to agree with")
        return 1

    baseline = guard.check(copy.deepcopy(record), unreadable)
    if baseline:
        print("FAIL: the real record already fails its own guard:")
        for problem in baseline:
            print("  -", problem)
        return 1
    print("  PASS  the real record passes the guard")

    def invent(record):
        record["plans"][0]["seats"] = 4
        record["plans"][0]["evidence"] = "assumed"

    def verify(record):
        record["plans"][0]["billingVerified"] = True

    def placeholder(record):
        record["blockedObservation"] = "{unreadable} imported folders could not be opened."

    def no_rule(record):
        record["blockedObservationRule"] = ""

    def as_number(record):
        """A storage figure with no source is the same defect as a seat count."""
        for entry in record["memory"]:
            entry["quotaTotal"] = 200

    cases = [
        ("an invented seat count is refused", invent, "seats"),
        ("verified billing with no cost is refused", verify, "billingVerified"),
        ("an unfilled placeholder is refused", placeholder, "{unreadable}"),
        ("a missing rule is refused", no_rule, "blockedObservationRule"),
        ("an invented storage quota is refused", as_number, "quotaTotal"),
    ]
    failures = 0
    for name, mutate, needle in cases:
        broken = copy.deepcopy(record)
        mutate(broken)
        problems = guard.check(broken, unreadable)
        hits = [p for p in problems if needle in p]
        if hits:
            print(f"  PASS  {name} -> {hits[0][:96]}")
        else:
            print(f"  FAIL  {name} -> {len(problems)} problem(s), none naming {needle!r}")
            failures += 1

    print()
    if failures:
        print(f"FAIL: {failures} case(s) went unnoticed")
        return 1
    print(f"PASS: {len(cases)} cases refused, and the real record still passes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
