#!/usr/bin/env python3
"""Negative tests for ops/check_estate_inventory.py.

A guard that only ever sees a correct file proves nothing. Each case below
takes the real snapshot, breaks exactly one thing, and asserts the guard
notices. If a case stops failing, the guard has gone blind.

    python3 ops/test_estate_inventory.py
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ops"))

from check_estate_inventory import check  # noqa: E402

SNAPSHOT_PATH = ROOT / "config" / "estate-census-2026-12-08.json"
if not SNAPSHOT_PATH.exists():
    SNAPSHOT_PATH = ROOT / "config" / "estate-snapshot-2026-11-29.json"
SNAPSHOT = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))

results: list[tuple[str, bool, str]] = []


def case(name: str, mutate, expect_substring: str) -> None:
    snapshot = copy.deepcopy(SNAPSHOT)
    mutate(snapshot)
    failures = check(snapshot)
    joined = " | ".join(failures)
    ok = any(expect_substring in f for f in failures)
    results.append((name, ok, joined or "(no failures — guard is blind here)"))


def find(snapshot: dict, repo_id: str) -> dict:
    return next(e for e in snapshot["repositories"] if e["id"] == repo_id)


CANON = "RThKg63yfhOpQstWxalkW"
DUP = "WI8gbY_SjyvzJh_AOqT_A"


# --- the real file must pass -------------------------------------------------
def _clean(snapshot: dict) -> None:
    pass


base_failures = check(copy.deepcopy(SNAPSHOT))
results.append(("real snapshot passes", not base_failures, " | ".join(base_failures) or "0 failures"))


case(
    "unknown role",
    lambda s: find(s, DUP).__setitem__("role", "miscellaneous"),
    "unknown role",
)

case(
    "second canonical repository",
    lambda s: find(s, DUP).update({"canonical": True, "role": "canonical-production"}),
    "expected exactly one canonical repository",
)

case(
    "canonical remote misspelled",
    lambda s: find(s, CANON).__setitem__("remote", "git@github.com:PMCOSMETICSHUB/pmcosmetics-empire-11countries.git"),
    "canonical remote is",
)

case(
    "canonical flag on a non-production role",
    lambda s: find(s, DUP).__setitem__("canonical", True),
    "marked canonical but role is",
)

case(
    "unreadable folder recorded as empty",
    lambda s: find(s, "6T2SwREn1NoScHB9KRw4U").__setitem__("readable", False),
    "unreadable folder recorded as empty",
)

case(
    "duplicate with no fingerprint",
    lambda s: find(s, DUP).__setitem__("fingerprint", None),
    "duplicate-import with no fingerprint",
)

case(
    "duplicate pointing at an undefined fingerprint",
    lambda s: find(s, DUP).__setitem__("fingerprint", "invented-fingerprint"),
    "is not defined in fingerprints",
)

case(
    "duplicate whose fingerprint no real entry holds",
    lambda s: (
        find(s, DUP).__setitem__("fingerprint", "solo-fingerprint"),
        s["fingerprints"].__setitem__("solo-fingerprint", {"entries": ["x"]}),
    ),
    "it is not a duplicate, it is the only copy",
)

case(
    "same repository listed twice",
    lambda s: s["repositories"].append(copy.deepcopy(find(s, DUP))),
    "listed 2 times",
)

case(
    "collection count is not an integer",
    lambda s: find(s, "default").__setitem__("counts", {"requests": "many", "scripts": 0, "ssh": 0, "browsers": 0}),
    "is not a non-negative integer",
)

case(
    "collection count is negative",
    lambda s: find(s, "default")["counts"].__setitem__("scripts", -1),
    "is not a non-negative integer",
)

case(
    "declared total disagrees with the file",
    lambda s: s["counts"].__setitem__("repositoriesObserved", 99),
    "but the file lists",
)

case(
    "no repositories at all",
    lambda s: s.__setitem__("repositories", []),
    "no repositories list",
)

# --- the drift that started this census ---------------------------------------
# scripts 28 / browsers 25 vs 30 / 39 vs 77 listed: three numbers for one fact,
# and nothing in the file said which scope each one measured. These cases make
# that impossible to repeat.

case(
    "a collection count states no measurement source",
    lambda s: find(s, "default")["counts"].pop("measuredBy", None),
    "state no measuredBy",
)

case(
    "a collection count states no measurement date",
    lambda s: find(s, "default")["counts"].pop("measuredAt", None),
    "state no measuredAt",
)

case(
    "a split script count does not add up",
    lambda s: find(s, "default")["counts"].__setitem__("scriptsTotal", 999),
    "but scriptsTotal says",
)

case(
    "a split is declared with no total",
    lambda s: find(s, "default")["counts"].pop("scriptsTotal", None),
    "no scriptsTotal is declared",
)

case(
    "an unreadable folder records no error message",
    lambda s: s["unreadableRepositories"][0].pop("error", None),
    "unreadable with no recorded error",
)

case(
    "an unreadable folder was never re-verified",
    lambda s: s["unreadableRepositories"][0].pop("reVerifiedAt", None),
    "never re-verified",
)

case(
    "the declared project count disagrees with the file",
    lambda s: s["counts"].__setitem__("readableProjects", 99),
    "counts.readableProjects=99",
)

case(
    "the declared unreadable count disagrees with the list",
    lambda s: s["counts"].__setitem__("unreadable", 1),
    "counts.unreadable=1",
)

# --- the numbers this review caught in the census itself --------------------
# All three were real: 24 channels where the registry holds 23, 6 unusable
# requests where the records hold 9, and 4 retired aliases where the map holds
# 5 keys because one of them is a comment. A figure typed beside its own source
# is the most convincing kind of wrong, so each is now a case that must fail.

case(
    "a channel count that does not match the registry",
    lambda s: s["estateAxes"]["connectors"].__setitem__("channels", 24),
    "estateAxes.connectors.channels says 24",
)

case(
    "a plan count that does not match the plans file",
    lambda s: s["estateAxes"]["plans"].__setitem__("count", 12),
    "estateAxes.plans.count says 12",
)

case(
    "a device count that does not match the plans file",
    lambda s: s["estateAxes"]["devices"].__setitem__("count", 9),
    "estateAxes.devices.count says 9",
)

case(
    "a platform count that does not match the platform registry",
    lambda s: s["estateAxes"]["platforms"].__setitem__("count", 99),
    "estateAxes.platforms.count says 99",
)

case(
    "a publish-ready count the evidence records do not support",
    lambda s: s["estateAxes"]["records"].__setitem__("publishReady", 1),
    "estateAxes.records.publishReady says 1",
)

case(
    "an approved-number count that does not match brand-identity",
    lambda s: s["estateAxes"]["numbers"].__setitem__("approved", 7),
    "estateAxes.numbers.approved says 7",
)

case(
    "a retired-alias count that counts every alias instead of the retired ones",
    lambda s: s["estateAxes"]["numbers"].__setitem__("retiredAliases", 5),
    "estateAxes.numbers.retiredAliases says 5",
)

case(
    "a junk-request total with no enumeration",
    lambda s: next(
        m for m in s["collectionCensus"]["measurements"] if m["id"] == "default"
    )["junkRequests"].__setitem__("enumerated", []),
    "junkRequests enumerates nothing",
)

case(
    "junk requests fewer than the endpoints they carry",
    lambda s: next(
        m for m in s["collectionCensus"]["measurements"] if m["id"] == "default"
    )["junkRequests"].__setitem__("requestsAffected", 3),
    "fewer requests than endpoints",
)

case(
    "the eight axes are missing altogether",
    lambda s: s.pop("estateAxes", None),
    "estateAxes is missing",
)

# --- the observation cross-check -------------------------------------------
# These six come from what actually went wrong, not from imagination. The
# census said 34 readable / 12 unreadable while the ids said 20 / 26, and the
# only reason it survived a green guard is that nothing compared the two.

ONE_UNREADABLE = "H3c-KmYdJ1a97sAHVqfp4"
ONE_READABLE = "xJmOQOvz8WzTP3VuD8Nwj"

case(
    "an unreadable folder quietly moved to the readable side",
    lambda s: (
        s["unreadableRepositories"].remove(
            next(e for e in s["unreadableRepositories"] if e["id"] == ONE_UNREADABLE)
        ),
        s["repositories"].append(
            {
                "id": ONE_UNREADABLE,
                "name": "Documents",
                "kind": "project",
                "source": "imported folder",
                "fingerprint": "swift-ai-starter",
                "readable": True,
                "role": "duplicate-import",
                "canonical": False,
            }
        ),
    ),
    "observed unreadable, recorded readable",
)

case(
    "a folder the observation proves readable is filed as unreadable",
    lambda s: (
        s["repositories"].remove(
            next(e for e in s["repositories"] if e["id"] == ONE_READABLE)
        ),
        s["unreadableRepositories"].append(
            {
                "id": ONE_READABLE,
                "name": "Review Checks",
                "error": "Failed to resolve the bookmark",
                "reVerifiedAt": "2026-12-08",
            }
        ),
    ),
    "observed readable, recorded unreadable",
)

case(
    "a folder filed as both readable and unreadable",
    lambda s: s["unreadableRepositories"].append(
        {
            "id": ONE_READABLE,
            "name": "Review Checks",
            "error": "Failed to resolve the bookmark",
            "reVerifiedAt": "2026-12-08",
        }
    ),
    "both readable and unreadable",
)

case(
    "a folder observed in the app is missing from both census lists",
    lambda s: s["repositories"].remove(
        next(e for e in s["repositories"] if e["id"] == ONE_READABLE)
    ),
    "appear in neither census list",
)

case(
    "a census entry that no measurement ever saw",
    lambda s: s["repositories"].append(
        {
            "id": "invented-repository-id",
            "name": "Invented",
            "kind": "project",
            "source": "imported folder",
            "fingerprint": None,
            "readable": True,
            "role": "component-standalone",
            "canonical": False,
        }
    ),
    "never observed in this measurement",
)

case(
    "the readable total drifts while the ids stay put",
    lambda s: s["counts"].__setitem__("readableEntries", 34),
    "counts.readableEntries=34 but the observation holds",
)

case(
    "the unreadable total drifts while the ids stay put",
    lambda s: s["counts"].__setitem__("unreadable", 12),
    "counts.unreadable=12 but the observation holds",
)

failed = [r for r in results if not r[1]]
for name, ok, detail in results:
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f"\n        -> {detail}"))

print()
print(f"{len(results) - len(failed)}/{len(results)} cases behaved as expected")
if failed:
    print("the guard is blind to the case(s) marked FAIL — fix it before trusting a green run")
sys.exit(1 if failed else 0)
