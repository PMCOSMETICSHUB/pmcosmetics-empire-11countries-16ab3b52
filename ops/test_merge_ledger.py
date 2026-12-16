#!/usr/bin/env python3
"""Test `ops/check_merge_ledger.py` against the real ledger.

The ledger guard caught its own first real defect: two rows said `merged` while
six of the nine files they named had never been copied in. A guard that found
that must be held to the same standard, so each case breaks one rule in the real
ledger and asserts the guard names it.

    python3 ops/test_merge_ledger.py
"""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUARD = ROOT / "ops" / "check_merge_ledger.py"
LEDGER = ROOT / "config" / "merge-ledger.json"
CENSUS = ROOT / "config" / "estate-census-2026-12-08.json"


def load_guard():
    if not GUARD.is_file():
        raise SystemExit(f"FAIL: {GUARD.relative_to(ROOT)} is missing — a ledger cannot "
                         "be checked by a file that is not there")
    spec = importlib.util.spec_from_file_location("check_merge_ledger", GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_ledger() -> dict:
    if not LEDGER.is_file():
        raise SystemExit(f"FAIL: {LEDGER.relative_to(ROOT)} is missing")
    return json.loads(LEDGER.read_text(encoding="utf-8"))


def merged_row(ledger: dict) -> dict:
    """A row to promote to `merged` for the test.

    The real ledger has no merged row any more — the guard found that both of them
    were overclaiming and they were corrected — so this takes any row that names
    target paths and makes it claim `merged`. A test that skipped itself because
    the defect had been fixed would stop testing the rule that found it.
    """
    for entry in ledger["components"]:
        if entry.get("status") == "merged":
            return entry
    for entry in ledger["components"]:
        if entry.get("targetPaths"):
            entry["status"] = "merged"
            entry.pop("presentPaths", None)
            entry.pop("missingPaths", None)
            return entry
    raise SystemExit("FAIL: no ledger row names a target path to test against")


def case_missing_target(ledger: dict) -> None:
    merged_row(ledger)["targetPaths"].append("ops/this-path-was-never-copied.py")


def case_undefined_status(ledger: dict) -> None:
    ledger["components"][0]["status"] = "probably-merged"


def case_partial_lies(ledger: dict) -> None:
    for entry in ledger["components"]:
        if entry.get("status") in ("partially-merged", "targets-missing"):
            entry["missingPaths"] = []
            return
    # If no row is partial, make one and tell the wrong story.
    row = merged_row(ledger)
    row["status"] = "partially-merged"
    row["presentPaths"] = row["targetPaths"]
    row["missingPaths"] = []


def case_duplicate_count(ledger: dict) -> None:
    for entry in ledger["components"]:
        if entry.get("duplicatesMeasured"):
            entry["duplicatesMeasured"]["count"] = 19
            return


def case_source_split(ledger: dict) -> None:
    for entry in ledger["components"]:
        if entry.get("sourceCount"):
            entry["sourceCount"]["readableVerified"] = 99
            return


def case_no_folders_on_record(ledger: dict) -> None:
    for entry in ledger["components"]:
        if entry.get("sourceCount"):
            entry["sourceCount"].pop("foldersOnRecord", None)
            return


def case_no_attribution(ledger: dict) -> None:
    for entry in ledger["components"]:
        if entry.get("sourceCount"):
            entry["sourceCount"].pop("measuredBy", None)
            return


CASES = [
    ("a merged row naming an absent file is refused", case_missing_target, "merged"),
    ("an undefined status is refused", case_undefined_status, "not defined"),
    ("a partial merge that tells the wrong story is refused", case_partial_lies, "partially-merged"),
    ("a duplicate count that disagrees with the census is refused", case_duplicate_count,
     "duplicatesMeasured"),
    ("a source split that does not add up is refused", case_source_split, "foldersOnRecord"),
    ("a source count with no total to add up to is refused", case_no_folders_on_record,
     "foldersOnRecord"),
    ("a source count with no measuredBy is refused", case_no_attribution, "measuredBy"),
]


def main() -> int:
    guard = load_guard()
    if not CENSUS.is_file():
        print(f"FAIL: {CENSUS.relative_to(ROOT)} is missing — duplicate counts have "
              "nothing to agree with")
        return 1
    ledger = load_ledger()
    files = guard.tree_files()

    baseline = guard.check(copy.deepcopy(ledger), files, full_tree=True)
    if baseline:
        print("FAIL: the real ledger already fails its own guard — fix the tree first:")
        for problem in baseline:
            print("  -", problem)
        return 1
    print("  PASS  the real ledger passes the guard")

    failures = 0
    for name, mutate, needle in CASES:
        broken = copy.deepcopy(ledger)
        mutate(broken)
        problems = guard.check(broken, files, full_tree=True)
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
    print(f"PASS: {len(CASES)} cases refused, and the real ledger still passes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
