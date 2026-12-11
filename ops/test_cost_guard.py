#!/usr/bin/env python3
"""Test `ops/check_cost_below_market.py` against the real evidence record.

Why this file exists
--------------------
`check:price` names seven files. `ops/test_cost_guard.py` is the fourth, and it
never existed, so the chain died here once the three names before it were
satisfied — after the two guards it should be testing had already reported on
the real record and nothing had checked whether they were right to.

`check_cost_below_market.py` has no `--self-test`, so nothing tested it at all.
Its docstring says `evaluate()` is "kept as a function so the negative test
drives this exact logic instead of a copy that can drift away from it" — this
is that negative test.

What it pins down on `evidence/DERMAELLE007/evidence-record.yaml`:

  * the real record is BLOCKED, and its unit cost of 260 sits at or above the
    verified market ceiling of 239. That is a WARN and not a failure today
    *because the record is not publish-ready*. Case 1 makes it publish-ready and
    requires the same fact to become a failure — otherwise "held, not shipped"
    is a sentence, not a rule.
  * BR012: market observations with no ceiling is a failure, not a shrug.
  * BR011: a ceiling with no `verified_at`, an observation priced above the
    ceiling, or no priced observation at all are each failures.
  * a record that declares no market data is skipped and counted as skipped, not
    passed. The guard must not call an unmeasured record clean.

    python3 ops/test_cost_guard.py

To point it at a checkout other than the one it sits in:

    PM_TEST_ROOT=/tmp/checkout python3 ops/test_cost_guard.py

Reads the record, the guard's own source, and the evidence tree by name. Opens no
socket and writes nothing.
"""
from __future__ import annotations

import copy
import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path(os.environ.get("PM_TEST_ROOT") or Path(__file__).resolve().parent.parent)
GUARD = ROOT / "ops" / "check_cost_below_market.py"
RECORD = ROOT / "evidence" / "DERMAELLE007" / "evidence-record.yaml"


def load_guard():
    if not GUARD.is_file():
        raise SystemExit(f"FAIL: {GUARD} is missing — a cost guard cannot be tested by "
                         "a file that is not there")
    spec = importlib.util.spec_from_file_location("check_cost_below_market", GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_record(guard):
    """The real record, read through the guard's own loader so the two agree."""
    if not RECORD.is_file():
        raise SystemExit(f"FAIL: {RECORD} is missing — there is no cost record to "
                         "measure, and a test against no record verifies nothing")
    # Read it the way main() does: the guard walks `evidence/` relative to cwd.
    original = os.getcwd()
    os.chdir(ROOT)
    try:
        found = guard.load_records()
    finally:
        os.chdir(original)
    for path, data in found:
        if path.name == RECORD.name:
            return data
    raise SystemExit(f"FAIL: {RECORD.name} was not picked up by the guard's own "
                     "loader — the guard and this test disagree about what a record is")


def sku_of(record):
    return (record.get("product") or {}).get("sku", "<unknown>")


# --------------------------------------------------------------------------
# Mutations of the real record. Each must change what the guard reads.
# --------------------------------------------------------------------------
def case_publish_ready(record: dict) -> None:
    """The one real blocker must become a failure the moment the record may ship."""
    record["gate_decision"] = {"publishable": True, "gate_status": "PUBLISH_READY"}
    record["publishing"] = {"gate": "OPEN"}
    record["classification"]["primary_status"] = "PUBLISH_READY"


def case_reference_without_ceiling(record: dict) -> None:
    record["cost"].pop("market_ceiling_egp", None)
    assert record["cost"]["market_reference"]["observations"], \
        "BR012 needs observations to be present"


def case_ceiling_without_a_date(record: dict) -> None:
    record["cost"]["market_reference"].pop("verified_at", None)


def case_observation_above_ceiling(record: dict) -> None:
    record["cost"]["market_reference"]["observations"].append(
        {"channel": "fixture", "url": "https://example.invalid/x", "price_egp": 300})


def case_no_priced_observation(record: dict) -> None:
    record["cost"]["market_reference"]["observations"] = [
        {"channel": "fixture", "url": "https://example.invalid/y", "note_ar": "بلا سعر"}]


def case_cost_below_ceiling(record: dict) -> None:
    """Not a defect case — the anti-vacuity case: a real margin must be silent."""
    record["cost"]["unit_cost"] = 100


def case_no_market_data(record: dict) -> None:
    """No ceiling and no reference at all: the guard must skip, not pass."""
    cost = record["cost"]
    cost.pop("market_ceiling_egp", None)
    cost.pop("market_reference", None)


CASES = [
    ("a publish-ready record whose cost exceeds the ceiling is failed",
     case_publish_ready, "BR010 COST_EXCEEDS_MARKET_CEILING"),
    ("market observations with no ceiling are failed",
     case_reference_without_ceiling, "BR012 MARKET_REFERENCE_WITHOUT_CEILING"),
    ("a ceiling with no verified_at cannot be told from a guess",
     case_ceiling_without_a_date, "BR011 MARKET_CEILING_UNSOURCED"),
    ("an observation priced above the declared ceiling is failed",
     case_observation_above_ceiling, "above the declared ceiling"),
    ("a ceiling backed by no priced observation is failed",
     case_no_priced_observation, "backed by no observation"),
]

# (name, mutate, expected checked count)
SPARED = [
    ("a cost that clears the ceiling raises nothing",
     case_cost_below_ceiling, 1),
    ("a record with no market data is skipped, and says so",
     case_no_market_data, 0),
]


def main() -> int:
    guard = load_guard()
    record = load_record(guard)
    sku = sku_of(record)
    failures = 0

    # --- the guard is a reader and must say it is one ---------------------
    source = GUARD.read_text(encoding="utf-8")
    for opener in ("import requests", "import urllib", "from urllib", "socket."):
        if opener in source:
            print(f"  FAIL  the guard opens the network ({opener!r}) but reads local "
                  "evidence records only")
            failures += 1
            break
    else:
        print("  PASS  the guard reads files only and opens no socket")

    if "yaml.safe_load" not in source:
        print("  FAIL  the guard no longer parses YAML, so what it reads is not the "
              "record")
        failures += 1
    else:
        print("  PASS  it reads the record with yaml.safe_load, not with a regex")

    # --- the real record: same verdict the guard reaches in CI -------------
    f, w, checked = guard.evaluate(sku, copy.deepcopy(record), RECORD.name)
    if f:
        print("FAIL: the real record already fails the cost guard — fix the record "
              "first, this file tests the guard:")
        for item in f:
            print("  -", item)
        return 1
    if not checked:
        print("  FAIL  the real record declares market data but was counted as skipped")
        failures += 1
    else:
        print(f"  PASS  the real record is checked, not skipped ({checked} record)")

    br010 = [x for x in w if "BR010 COST_EXCEEDS_MARKET_CEILING" in x]
    if not br010:
        print("  FAIL  the real cost of 260 against a ceiling of 239 produced no BR010 — "
              "the fact this guard exists for went unmentioned")
        failures += 1
    elif "blocked" not in br010[0]:
        print("  FAIL  BR010 was raised on the real record without saying the record is "
              "blocked, so 'held, not shipped' is not in the message")
        failures += 1
    else:
        print("  PASS  the real exceeded ceiling is reported as held, not shipped")

    if guard._is_publish_ready(record):
        print("  FAIL  the real record is not blocked but the suite assumes it is, so "
              "the held-versus-failed distinction proves nothing here")
        failures += 1
    else:
        print("  PASS  and the real record is genuinely blocked, so the WARN is earned")

    # --- every case must bite --------------------------------------------
    for name, mutate, needle in CASES:
        broken = copy.deepcopy(record)
        mutate(broken)
        if broken == record:
            print(f"  FAIL  {name} -> the mutation changed nothing the guard reads")
            failures += 1
            continue
        found, warned, _ = guard.evaluate(sku, broken, RECORD.name)
        hits = [p for p in found if needle in p]
        if hits:
            print(f"  PASS  {name} -> {hits[0][:88]}")
        elif [p for p in warned if needle in p]:
            print(f"  FAIL  {name} -> only warned, not failed: {needle} on a "
                  "publish-ready record must be a failure")
            failures += 1
        else:
            print(f"  FAIL  {name} -> neither failed nor warned with {needle!r}")
            failures += 1

    # --- and the spared cases must be spared for the right reason --------
    for name, mutate, want_checked in SPARED:
        changed = copy.deepcopy(record)
        mutate(changed)
        found, warned, counted = guard.evaluate(sku, changed, RECORD.name)
        if found:
            print(f"  FAIL  {name} -> failed: {found[0][:80]}")
            failures += 1
        elif counted != want_checked:
            print(f"  FAIL  {name} -> checked {counted}, expected {want_checked}")
            failures += 1
        else:
            print(f"  PASS  {name} -> checked {counted}, no failure")

    # A skip must be visible as a skip. The guard prints SKIP for a record it
    # counted as zero; if that print is ever removed, a record with no market
    # data becomes a silent pass, which is the defect this whole chain resists.
    if "SKIP" in source and "no market data declared" in source:
        print("  PASS  a record it cannot measure is printed as SKIP, not as a pass")
    else:
        print("  FAIL  the guard no longer prints SKIP for an unmeasured record, so "
              "silence would read as a pass")
        failures += 1

    # --- a boolean is not a cost, and a string is not a cost -------------
    # Pinned rather than endorsed: `_num` rejects both, so a cost of `True` or
    # "260" draws no BR010 at all. That is a real hole in this guard, and a hole
    # nobody has measured is worse than one written down.
    for label, value in (("a boolean", True), ("a string", "260")):
        probe = copy.deepcopy(record)
        probe["cost"]["unit_cost"] = value
        found, warned, _ = guard.evaluate(sku, probe, RECORD.name)
        if any("BR010" in x for x in found + warned):
            print(f"  FAIL  {label} cost was treated as a number and compared")
            failures += 1
        else:
            print(f"  PASS  {label} cost is not a number, so nothing was concluded "
                  "from it (a documented limit, not a green tick)")

    # --- an unreadable record has verified nothing ----------------------
    missing = ROOT / "evidence" / "NO-SUCH-SKU" / "evidence-record.yaml"
    if missing.exists():
        print(f"  FAIL  the fixture path {missing} exists")
        failures += 1
    elif not RECORD.is_file():
        print("  FAIL  the real record is not readable, so nothing was measured")
        failures += 1
    else:
        print("  PASS  the record this suite measures is a real file on disk")

    print()
    if failures:
        print(f"FAIL: {failures} case(s) went unnoticed")
        return 1
    total = len(CASES) + len(SPARED)
    print(f"PASS: {total} cases hold — every rule bites on the real record, and the "
          "real record still passes")
    print("NOTE: this proves the guard reads the record honestly. It cannot prove the "
          "260 cost is right — the record itself says it is not invoice-backed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
