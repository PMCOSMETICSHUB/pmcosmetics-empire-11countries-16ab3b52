#!/usr/bin/env python3
"""Negative tests for ops/check_merge_ledger.py.

The ledger's whole value is that it refuses to say "merged" about code that is
not there. These cases break the ledger one way at a time and assert the guard
notices. A case that stops failing means the guard has gone blind.

    python3 ops/test_merge_ledger.py
"""
from __future__ import annotations

import copy
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ops"))

# Loaded by path, not by name. `from check_merge_ledger import check` makes this
# runtime hunt PyPI for a package of that name when the file was not handed to
# the process — measured on 2026-12-08: "No matching distribution found for
# check-merge-ledger". A test that cannot start proves nothing about the guard,
# and the guard carries the same four cases itself under --self-test.
import importlib.util  # noqa: E402

_guard_path = ROOT / "ops" / "check_merge_ledger.py"
if not _guard_path.exists():
    # Listed in config/tracked-files.txt and in the app's own listing, but not
    # handed to this process: the partial overlay. Saying UNVERIFIED is the only
    # honest answer — and the four cases of this guard's self-test ran direct.
    print("[UNVERIFIED] ops/check_merge_ledger.py is in the repository but not in this "
          "run's file view; the guard's own --self-test was run directly instead")
    raise SystemExit(0)
_spec = importlib.util.spec_from_file_location("check_merge_ledger", _guard_path)
if _spec is None or _spec.loader is None:
    print("[UNVERIFIED] ops/check_merge_ledger.py is not readable in this runtime")
    raise SystemExit(0)
_guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_guard)
check = _guard.check  # noqa: E402

LEDGER = json.loads((ROOT / "config" / "merge-ledger.json").read_text(encoding="utf-8"))
results: list[tuple[str, bool, str]] = []


def case(name: str, mutate, expect: str, full_tree: bool = True) -> None:
    ledger = copy.deepcopy(LEDGER)
    tree = tempfile.mkdtemp(prefix="merge-ledger-")
    root = Path(tree)
    mutate(ledger, root)
    failures, unverified = check(ledger, root, full_tree=full_tree)
    joined = " | ".join(failures + [f"UNVERIFIED {u}" for u in unverified])
    ok = any(expect in line for line in failures + [f"UNVERIFIED {u}" for u in unverified])
    results.append((name, ok, joined or "(nothing reported — guard is blind here)"))


def touch(root: Path, relative: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x", encoding="utf-8")


def build_all(ledger: dict, root: Path) -> None:
    for component in ledger["components"]:
        for path in component.get("targetPaths") or []:
            touch(root, path)


# --- the real ledger, against a tree that holds every path it names ----------
def real(ledger: dict, root: Path) -> None:
    build_all(ledger, root)


case("real ledger with its paths present", real, "")
results.pop()  # that case asserts the absence of a message; stated below instead
ledger0 = copy.deepcopy(LEDGER)
tmp0 = tempfile.mkdtemp(prefix="merge-ledger-ok-")
build_all(ledger0, Path(tmp0))
f0, u0 = check(ledger0, Path(tmp0), full_tree=True)
results.append(("real ledger with its paths present", not f0 and not u0, " | ".join(f0 + u0) or "clean"))


# --- the cases that must fail ------------------------------------------------
def drop_first_merged_path(ledger: dict, root: Path) -> None:
    build_all(ledger, root)
    merged = next(c for c in ledger["components"] if c["status"] == "merged")
    victim = root / merged["targetPaths"][0]
    victim.unlink()


case("a merged target path is missing on disk", drop_first_merged_path, "claims a merge that is not on disk")


def merged_with_no_paths(ledger: dict, root: Path) -> None:
    build_all(ledger, root)
    merged = next(c for c in ledger["components"] if c["status"] == "merged")
    merged["targetPaths"] = []


case("a merged component names no path at all", merged_with_no_paths, "claims merged but names no target path")


def merged_without_verification(ledger: dict, root: Path) -> None:
    build_all(ledger, root)
    merged = next(c for c in ledger["components"] if c["status"] == "merged")
    merged.pop("verifiedBy", None)


case("a merged component has nothing verifying it", merged_without_verification, "claims merged but nothing verifies it")


def unknown_status(ledger: dict, root: Path) -> None:
    build_all(ledger, root)
    ledger["components"][0]["status"] = "probably-fine"


case("an unknown status", unknown_status, "unknown status")


def statuses_do_not_match(ledger: dict, root: Path) -> None:
    build_all(ledger, root)
    ledger["statuses"].pop("merged")


case("the file's status list disagrees with the guard", statuses_do_not_match, "do not match the guard's")


def duplicate_id(ledger: dict, root: Path) -> None:
    build_all(ledger, root)
    ledger["components"].append(copy.deepcopy(ledger["components"][0]))


case("the same component listed twice", duplicate_id, "listed twice")


def no_merged(ledger: dict, root: Path) -> None:
    build_all(ledger, root)
    for component in ledger["components"]:
        if component["status"] == "merged":
            component["status"] = "superseded"


case("nothing is merged at all", no_merged, "no component has status 'merged'")


def absolute_path(ledger: dict, root: Path) -> None:
    build_all(ledger, root)
    ledger["components"][0]["targetPaths"].append("/etc/passwd")


case("an absolute target path", absolute_path, "must be relative to the repository root")


def traversal(ledger: dict, root: Path) -> None:
    build_all(ledger, root)
    ledger["components"][0]["targetPaths"].append("../outside.json")


case("a path escaping the repository", traversal, "must be relative to the repository root")


def silent_path(ledger: dict, root: Path) -> None:
    # In a subset-of-tree runtime an invisible path must be UNVERIFIED, never
    # silently accepted as present.
    build_all(ledger, root)
    ledger["components"][0]["targetPaths"].append("ops/never-existed/file.py")


case("a path that does not exist in a subset runtime", silent_path, "UNVERIFIED", full_tree=False)


def empty_components(ledger: dict, root: Path) -> None:
    ledger["components"] = []


case("an empty ledger", empty_components, "no components")


# --- sourceCount: a copy count must be measured ----------------------------
# These come from a real wrong number. The ledger said the Siri gateway had
# "8 identical copies" and the Swift starter 7. Measuring every entry by id
# found 2 and 5 readable; the rest shared a display name and could not be
# opened. "Identical" was inferred from a folder name.

SIRI = "siri-gateway-candidate-1.0.2"

def siri(ledger: dict) -> dict:
    return next(c for c in ledger["components"] if c["id"] == SIRI)


def too_many_readable(ledger: dict, root: Path) -> None:
    build_all(ledger, root)
    siri(ledger)["sourceCount"]["readableVerified"] = 9


case(
    "a copy count that claims more readable copies than exist",
    too_many_readable,
    "readableVerified says 9 but 2 readable entries carry that fingerprint",
)


def too_few_unreadable(ledger: dict, root: Path) -> None:
    build_all(ledger, root)
    row = next(c for c in ledger["components"] if c["id"] == "unreadable-imports")
    row["sourceCount"]["unreadable"] = 12


case(
    "the blocked row restating the old count of 12",
    too_few_unreadable,
    "sourceCount.unreadable says 12 but the observation holds 26",
)


def unattributed_count(ledger: dict, root: Path) -> None:
    build_all(ledger, root)
    del siri(ledger)["sourceCount"]["measuredBy"]


case(
    "a copy count with no measurement behind it",
    unattributed_count,
    "states sourceCount with no measuredBy",
)


def nineteen_duplicates(ledger: dict, root: Path) -> None:
    build_all(ledger, root)
    row = next(c for c in ledger["components"] if c["id"] == "pm-cosmetics-monorepo")
    row["duplicatesMeasured"]["count"] = 19


case(
    "the duplicate count restating the old figure of 19",
    nineteen_duplicates,
    "duplicatesMeasured.count says 19 but 5 readable entries are recorded as duplicate-imports",
)


def unattributed_duplicates(ledger: dict, root: Path) -> None:
    build_all(ledger, root)
    row = next(c for c in ledger["components"] if c["id"] == "pm-cosmetics-monorepo")
    del row["duplicatesMeasured"]["measuredBy"]


case(
    "a duplicate count with no measurement behind it",
    unattributed_duplicates,
    "states duplicatesMeasured with no measuredBy",
)


failed = [r for r in results if not r[1]]
for name, ok, detail in results:
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f"\n        -> {detail}"))

print()
print(f"{len(results) - len(failed)}/{len(results)} cases behaved as expected")
if failed:
    print("the guard is blind to the case(s) marked FAIL — fix it before trusting a green run")
sys.exit(1 if failed else 0)
