#!/usr/bin/env python3
"""Test `ops/check_price_above_cost.py` against the real price records.

Why this file exists
--------------------
`check:price` named six files and held two. `ops/test_price_guard.py` was the
third name, so CI step 32 died on `[Errno 2]` after the guard above it had
already run — the honest guard never got as far as being checked itself.

The guard already carries `--self-test` over synthetic fixtures, which proves
its rules bite on a dictionary it was handed. What that cannot prove is what
this file exists for: that the rules still bite on **the records in this
repository**, and that the guard's own verdict on them is the honest one.
A self-test passes happily on a matured fiction; these cases mutate the real
`config/storefront-price-audit.json` and `config/owner-pricing-decisions.json`
and assert the guard names what the mutation broke.

Two things are checked that a fixture cannot check:

  * the real audit records no cost, and the guard says UNVERIFIED — never PASS.
    A guard that printed UNVERIFIED unconditionally would be just as blind, so
    the spared cases put one real cost into the real audit and require the note
    to disappear, and put a boolean there and require it to stay.
  * the real DERMAELLE007 decision (239 EGP, −1,008 against a 260 cost) is an
    owner decision on the record, so it is reported and not failed. The cases
    strip the reason that makes it a decision, and require the failure.

    python3 ops/test_price_guard.py

To point it at a checkout other than the one it sits in (a throwaway copy, a CI
artifact unpacked elsewhere):

    PM_TEST_ROOT=/tmp/checkout python3 ops/test_price_guard.py

Reads config files and the guard's own source. Reads no network, writes nothing.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import os
import sys
from pathlib import Path

ROOT = Path(os.environ.get("PM_TEST_ROOT") or Path(__file__).resolve().parent.parent)
GUARD = ROOT / "ops" / "check_price_above_cost.py"
AUDIT = ROOT / "config" / "storefront-price-audit.json"
DECISIONS = ROOT / "config" / "owner-pricing-decisions.json"


def load_guard():
    if not GUARD.is_file():
        raise SystemExit(f"FAIL: {GUARD} is missing — a price guard cannot be tested "
                         "by a file that is not there")
    spec = importlib.util.spec_from_file_location("check_price_above_cost", GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_json(path: Path, what: str) -> dict:
    if not path.is_file():
        raise SystemExit(f"FAIL: {path} is missing — {what} has nothing to be "
                         "measured against")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit(f"FAIL: {path} is not an object")
    return data


# --------------------------------------------------------------------------
# Mutations. Each one must change what the guard reads, or it is not a test.
# --------------------------------------------------------------------------
def case_hide_the_limit(audit: dict, decisions: dict) -> None:
    """Drop the audit's own declaration that it records no cost."""
    audit.pop("methodLimit", None)


def case_empty_audit(audit: dict, decisions: dict) -> None:
    audit["products"] = []


def case_strip_the_reason(audit: dict, decisions: dict) -> None:
    """The real decision loses the reason that makes it a decision, not a loss."""
    for row in decisions.get("decisions") or []:
        if (row.get("evidence") or {}).get("netAtThisPrice") is not None:
            row["reason"] = ""
            return


def case_short_reason(audit: dict, decisions: dict) -> None:
    for row in decisions.get("decisions") or []:
        if (row.get("evidence") or {}).get("netAtThisPrice") is not None:
            row["reason"] = "clearance"
            return


def case_a_cost_arrives(audit: dict, decisions: dict) -> None:
    """One real cost in the audit must silence UNVERIFIED.

    This is the anti-vacuity case: a guard that always printed UNVERIFIED would
    pass every other case here and would be measuring nothing.
    """
    audit["products"] = list(audit.get("products") or [])
    audit["products"].append({"price": 500, "cost": 200, "verdict": "PLAUSIBLE"})


def case_cost_is_a_boolean(audit: dict, decisions: dict) -> None:
    """`True` is not a cost. A guard that read it as one would price against 1 EGP."""
    audit["products"] = list(audit.get("products") or [])
    audit["products"].append({"price": 500, "cost": True, "verdict": "PLAUSIBLE"})


def case_priced_decision_with_nothing_behind_it(audit: dict, decisions: dict) -> None:
    decisions.setdefault("decisions", []).append({"sku": "FIXTURE-NO-COST",
                                                  "price_egp": 400})


CASES = [
    ("an audit that hides its own cost limit is refused",
     case_hide_the_limit, "does not declare that limit"),
    ("an audit with no products is refused",
     case_empty_audit, "holds no products"),
    ("the real decision with its reason stripped is refused",
     case_strip_the_reason, "too short to be a decision"),
    ("a one-word reason does not excuse the real loss",
     case_short_reason, "too short to be a decision"),
    ("a priced decision with no cost and no reason is refused",
     case_priced_decision_with_nothing_behind_it, "no cost and no reason"),
]

# (name, mutate, expected with_cost, expected UNVERIFIED presence)
SPARED = [
    ("one recorded cost silences UNVERIFIED rather than being ignored",
     case_a_cost_arrives, 1, False),
    ("a boolean is not a cost, so it cannot silence UNVERIFIED",
     case_cost_is_a_boolean, 0, True),
]


def main() -> int:
    guard = load_guard()
    audit = load_json(AUDIT, "the price audit")
    decisions = load_json(DECISIONS, "the owner's priced decisions")
    failures = 0

    # --- the guard is a reader, and must say it is one --------------------
    source = GUARD.read_text(encoding="utf-8")
    for opener in ("import requests", "import urllib", "from urllib", "socket."):
        if opener in source:
            print(f"  FAIL  the guard opens the network ({opener!r}) but claims to read "
                  "records only")
            failures += 1
            break
    else:
        print("  PASS  the guard reads files only and opens no socket")

    # --- baseline: the real records must pass, and must not pass emptily --
    problems, notes, facts = guard.evaluate(copy.deepcopy(audit),
                                           copy.deepcopy(decisions))
    if problems:
        print("FAIL: the real price records already fail the guard — fix the records "
              "first, this file tests the guard and not them:")
        for problem in problems:
            print("  -", problem)
        return 1
    print("  PASS  the real price records pass the guard")

    if facts["with_cost"]:
        print(f"  FAIL  the real audit records {facts['with_cost']} cost(s): this suite "
              "assumes it records none, so its UNVERIFIED case is no longer the truth")
        failures += 1
    else:
        print(f"  PASS  the real audit records {facts['priced']} price(s) and 0 cost(s)")

    if not any("UNVERIFIED" in n for n in notes):
        print("  FAIL  the real audit records no cost and the guard did not say "
              "UNVERIFIED — a silent pass is the defect this guard exists for")
        failures += 1
    else:
        print("  PASS  and it is reported as UNVERIFIED, never as a clean margin")

    if not any("BELOW COST" in n for n in notes):
        print("  FAIL  the real below-cost decision was neither failed nor reported — "
              "a decided loss must be printed")
        failures += 1
    else:
        print("  PASS  the real already-decided loss is printed as a decision")

    # --- every case must bite --------------------------------------------
    for name, mutate, needle in CASES:
        broken_audit = copy.deepcopy(audit)
        broken_decisions = copy.deepcopy(decisions)
        mutate(broken_audit, broken_decisions)

        if broken_audit == audit and broken_decisions == decisions:
            print(f"  FAIL  {name} -> the mutation changed nothing the guard reads")
            failures += 1
            continue

        found, _, _ = guard.evaluate(broken_audit, broken_decisions)
        hits = [p for p in found if needle in p]
        if hits:
            print(f"  PASS  {name} -> {hits[0][:92]}")
        else:
            print(f"  FAIL  {name} -> {len(found)} problem(s), none naming {needle!r}")
            failures += 1

    # --- and every spared case must be spared for the right reason -------
    # The two cases pull in opposite directions on purpose: one proves the note
    # can disappear, the other proves it cannot disappear for a fake cost. A
    # guard that printed UNVERIFIED unconditionally would pass the second and
    # fail the first, and a guard that counted `True` as a cost would fail too.
    for name, mutate, want_cost, want_unverified in SPARED:
        changed_audit = copy.deepcopy(audit)
        changed_decisions = copy.deepcopy(decisions)
        mutate(changed_audit, changed_decisions)
        _, changed_notes, changed_facts = guard.evaluate(changed_audit,
                                                        changed_decisions)
        said_unverified = any("UNVERIFIED" in n for n in changed_notes)
        if changed_facts["with_cost"] != want_cost:
            print(f"  FAIL  {name} -> with_cost is {changed_facts['with_cost']}, "
                  f"expected {want_cost}")
            failures += 1
        elif said_unverified != want_unverified:
            print(f"  FAIL  {name} -> UNVERIFIED is "
                  f"{'present' if said_unverified else 'absent'}, expected "
                  f"{'present' if want_unverified else 'absent'}")
            failures += 1
        else:
            print(f"  PASS  {name} -> with_cost {want_cost}, UNVERIFIED "
                  f"{'present' if want_unverified else 'gone'}")

    # --- an unreadable file has verified nothing -------------------------
    for label, target in (("a missing audit file", ROOT / "config" / "no-such-audit.json"),
                          ("a missing decisions file",
                           ROOT / "config" / "no-such-decisions.json")):
        try:
            guard.read_json(target)
        except SystemExit as exc:
            if "missing" in str(exc) or "unreadable" in str(exc):
                print(f"  PASS  {label} is refused rather than treated as empty")
            else:
                print(f"  FAIL  {label} exited for the wrong reason: {exc}")
                failures += 1
        else:
            print(f"  FAIL  {label} was accepted — an unreadable file verified nothing")
            failures += 1

    print()
    if failures:
        print(f"FAIL: {failures} case(s) went unnoticed")
        return 1
    total = len(CASES) + len(SPARED)
    print(f"PASS: {total} cases hold — every rule bites on the real records, and the "
          "real records still pass")
    print("NOTE: this proves the guard reads these files honestly. It cannot prove a "
          "purchase cost that was never written down.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
