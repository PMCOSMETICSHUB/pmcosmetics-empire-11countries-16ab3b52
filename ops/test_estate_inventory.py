#!/usr/bin/env python3
"""Exercise `ops/check_estate_inventory.py` so its rules cannot rot.

The census guard exists because a hand-written count became a comfortable
fiction: 34 readable where the app reported 20, 24 channels where the registry
held 23. A guard like that must itself be tested, or it becomes the next number
nobody recounts.

Each case takes the real census, breaks exactly one rule, and asserts the guard
names it. The baseline must pass first: a suite that starts from a failing tree
proves nothing about what it is testing.

    python3 ops/test_estate_inventory.py
"""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUARD = ROOT / "ops" / "check_estate_inventory.py"
CENSUS = ROOT / "config" / "estate-census-2026-12-08.json"


def load_guard():
    if not GUARD.is_file():
        raise SystemExit(f"FAIL: {GUARD.relative_to(ROOT)} is missing — the census "
                         "cannot be checked by a file that is not there")
    spec = importlib.util.spec_from_file_location("check_estate_inventory", GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def base_snapshot() -> dict:
    if not CENSUS.is_file():
        raise SystemExit(f"FAIL: {CENSUS.relative_to(ROOT)} is missing — there is no "
                         "census to test the census guard against")
    return json.loads(CENSUS.read_text(encoding="utf-8"))


def first_of(snapshot: dict, predicate):
    for entry in snapshot.get("repositories") or []:
        if predicate(entry):
            return entry
    return None


def case_unknown_role(snap: dict) -> None:
    entry = (snap.get("repositories") or [None])[0]
    entry["role"] = "mystery-role"


def case_two_canonical(snap: dict) -> None:
    for entry in snap.get("repositories") or []:
        if entry.get("role") != "canonical-production":
            entry["canonical"] = True


def case_unreadable_as_empty(snap: dict) -> None:
    entry = first_of(snap, lambda e: e.get("role") == "empty") or \
        (snap.get("repositories") or [None])[0]
    entry["role"] = "empty"
    entry["readable"] = False


def case_duplicate_without_fingerprint(snap: dict) -> None:
    entry = first_of(snap, lambda e: e.get("role") == "duplicate-import") or \
        (snap.get("repositories") or [None])[0]
    entry["role"] = "duplicate-import"
    entry.pop("fingerprint", None)


def case_count_without_source(snap: dict) -> None:
    entry = first_of(snap, lambda e: e.get("kind") == "collection")
    if entry:
        entry.setdefault("counts", {}).pop("measuredBy", None)


def case_split_does_not_add_up(snap: dict) -> None:
    entry = first_of(snap, lambda e: (e.get("counts") or {}).get("inFolders"))
    if entry:
        entry["counts"]["scriptsTotal"] = entry["counts"].get("scriptsTotal", 0) + 7


def case_axes_disagree(snap: dict) -> None:
    axes = snap.setdefault("estateAxes", {}).setdefault("connectors", {})
    axes["channels"] = (axes.get("channels") or 0) + 5


def case_retired_aliases_count_approved(snap: dict) -> None:
    """The defect this suite was written after: an approved alias counted as retired."""
    axes = snap.setdefault("estateAxes", {}).setdefault("numbers", {})
    axes["retiredAliases"] = (axes.get("retiredAliases") or 0) + 1


def case_observed_totals_disagree(snap: dict) -> None:
    counts = snap.setdefault("counts", {})
    counts["repositoriesObserved"] = (counts.get("repositoriesObserved") or 0) + 3


CASES = [
    ("an unknown role is refused", case_unknown_role, "role"),
    ("a second canonical entry is refused", case_two_canonical, "canonical"),
    ("an unreadable folder recorded as empty is refused", case_unreadable_as_empty, "empty"),
    ("a duplicate with no fingerprint is refused", case_duplicate_without_fingerprint, "fingerprint"),
    ("a collection count with no measuredBy is refused", case_count_without_source, "measuredBy"),
    ("a split total that does not add up is refused", case_split_does_not_add_up, "scriptsTotal"),
    ("a derived axis that disagrees with its file is refused", case_axes_disagree, "channels"),
    ("an approved alias counted as retired is refused", case_retired_aliases_count_approved,
     "retiredAliases"),
    ("a declared total that disagrees with the set is refused", case_observed_totals_disagree,
     "repositoriesObserved"),
]


def main() -> int:
    guard = load_guard()
    base = base_snapshot()

    baseline = guard.check(copy.deepcopy(base))
    if baseline:
        print("FAIL: the census already fails its own guard — fix the tree before "
              "testing the guard:")
        for failure in baseline:
            print("  -", failure)
        return 1
    print("  PASS  the real census passes the guard")

    failures = 0
    for name, mutate, needle in CASES:
        snap = copy.deepcopy(base)
        mutate(snap)
        problems = guard.check(snap)
        hits = [p for p in problems if needle in p]
        if hits:
            print(f"  PASS  {name} -> {hits[0][:96]}")
        else:
            print(f"  FAIL  {name} -> the guard reported {len(problems)} problem(s), "
                  f"none naming {needle!r}")
            failures += 1

    print()
    if failures:
        print(f"FAIL: {failures} case(s) went unnoticed")
        return 1
    print(f"PASS: {len(CASES)} cases refused, and the real census still passes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
