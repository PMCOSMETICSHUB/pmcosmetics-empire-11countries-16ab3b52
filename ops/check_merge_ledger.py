#!/usr/bin/env python3
"""Hold the merge ledger to what is actually in this checkout.

The ledger exists because a merge that is claimed but not made is worse than no
merge: the estate then has two beliefs about one component, and the wrong one is
the one people read. So every row is checked against the tree, not against its
own prose:

  1. Every `status` is one the ledger defines. An undefined status is a row
     nobody can interpret, which is the same as no status.
  2. A `merged` row's every targetPath exists. That is the ledger's own
     `mergeRule`, and it is the rule that used to be broken: `merged` was
     written by hand while six of the files it named were never copied.
  3. A `partially-merged` row states `presentPaths` and `missingPaths` that are
     exactly the split the tree shows. A partial merge may exist — copying some
     files and stopping is a real outcome — but it may not be described loosely,
     because a loose description reads as complete.
  4. `superseded` and `unrelated` rows with targetPaths must still have them, so
      a row cannot use "superseded" to hide a missing file.
  5. A `sourceCount` split must be arithmetic: readableVerified +
     unreadableSameName must equal the folders on record, and the
     `duplicatesMeasured.count` must equal the census's duplicate-import rows.
     Two rows claimed 19 and 8 copies where the census measured 5 and 2.
  6. `--full-tree` also checks that a target path is a file and not a directory,
     because a directory with the right name holds none of the code.

Reads the ledger, the census and the tree. Writes nothing, opens no connection.

    python3 ops/check_merge_ledger.py
    python3 ops/check_merge_ledger.py --full-tree
    python3 ops/check_merge_ledger.py --self-test
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEDGER = ROOT / "config" / "merge-ledger.json"
CENSUS = ROOT / "config" / "estate-census-2026-12-08.json"

REQUIRED_STATUS_FIELDS = {
    "merged": (),
    "partially-merged": ("presentPaths", "missingPaths"),
    "targets-missing": ("presentPaths", "missingPaths"),
    "superseded": (),
    "pending-owner-decision": (),
    "blocked-readonly": (),
    "unrelated": (),
}


def load(path: Path):
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise SystemExit(f"FAIL: {path.relative_to(ROOT)} is not valid JSON: {error}")


def tree_files() -> set[str]:
    """Every file in this checkout, relative to the root, posix separators.

    Uses the working tree rather than git so the guard is honest on an export
    as well as on a clone. A path that does not appear here does not exist.
    """
    out: set[str] = set()
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        parts = path.relative_to(ROOT).parts
        if ".git" in parts or "node_modules" in parts:
            continue
        out.add(path.relative_to(ROOT).as_posix())
    return out


def census_duplicates() -> int | None:
    census = load(CENSUS)
    if census is None:
        return None
    return sum(1 for e in census.get("repositories") or []
               if e.get("role") == "duplicate-import")


def census_counts() -> dict | None:
    census = load(CENSUS)
    if census is None:
        return None
    return census.get("counts") or {}


def check(ledger: dict, files: set[str], full_tree: bool = False) -> list[str]:
    problems: list[str] = []

    statuses = ledger.get("statuses") or {}
    if not statuses:
        problems.append("the ledger defines no statuses — a row's status would mean "
                        "whatever the reader guessed")
    components = ledger.get("components")
    if not isinstance(components, list) or not components:
        return problems + ["the ledger has no components list"]

    duplicates = census_duplicates()
    counts = census_counts()
    seen_ids = set()

    for entry in components:
        cid = entry.get("id")
        if not cid:
            problems.append("a component has no id")
            continue
        if cid in seen_ids:
            problems.append(f"{cid}: listed twice")
        seen_ids.add(cid)

        status = entry.get("status")
        if statuses and status not in statuses:
            problems.append(f"{cid}: status {status!r} is not defined in the ledger's "
                            "own statuses block")
            continue
        for field in REQUIRED_STATUS_FIELDS.get(status, ()):
            if not isinstance(entry.get(field), list):
                problems.append(f"{cid}: a {status} row must state {field} as a list — "
                                "a partial merge described loosely reads as complete")

        targets = entry.get("targetPaths") or []
        if not isinstance(targets, list):
            problems.append(f"{cid}: targetPaths is not a list")
            continue

        present = [t for t in targets if t in files]
        missing = [t for t in targets if t not in files]

        if status == "merged" and missing:
            problems.append(f"{cid}: claims merged, but {len(missing)} of its "
                            f"{len(targets)} target path(s) are not in this checkout: "
                            + ", ".join(missing[:6]))
        elif status in ("superseded", "unrelated") and missing:
            problems.append(f"{cid}: is {status} yet names target path(s) that do not "
                            "exist: " + ", ".join(missing[:6]))
        elif status in ("partially-merged", "targets-missing"):
            declared_present = sorted(entry.get("presentPaths") or [])
            declared_missing = sorted(entry.get("missingPaths") or [])
            if declared_present != sorted(present) or declared_missing != sorted(missing):
                problems.append(f"{cid}: a {status} row states {len(declared_present)} "
                                f"present / {len(declared_missing)} missing, but the tree "
                                f"holds {len(present)} present / {len(missing)} missing")
            if status == "targets-missing" and present:
                problems.append(f"{cid}: is targets-missing yet {len(present)} of its "
                                "target paths are present — say what actually arrived")

        if full_tree:
            for target in present:
                path = ROOT / target
                if not path.is_file():
                    problems.append(f"{cid}: target {target} exists but is not a file")

        source_count = entry.get("sourceCount") or {}
        if source_count:
            for field in ("measuredBy",):
                if not str(source_count.get(field) or "").strip():
                    problems.append(f"{cid}: sourceCount states no {field} — a count "
                                    "that cannot be attributed cannot be corrected")
            readable = source_count.get("readableVerified")
            unreadable = source_count.get("unreadableSameName")
            if isinstance(readable, int) and isinstance(unreadable, int) and counts:
                observed = counts.get("repositoriesObserved")
                total = source_count.get("foldersOnRecord")
                if total is None:
                    # The split has to add up to something stated, or it is prose.
                    problems.append(f"{cid}: sourceCount states {readable} readable + "
                                    f"{unreadable} unreadable but no foldersOnRecord, "
                                    "so its parts prove nothing")
                elif readable + unreadable != total:
                    problems.append(f"{cid}: sourceCount {readable} + {unreadable} = "
                                    f"{readable + unreadable}, but foldersOnRecord is {total}")

        duplicates_measured = entry.get("duplicatesMeasured") or {}
        if duplicates_measured:
            count = duplicates_measured.get("count")
            if duplicates is not None and count != duplicates:
                problems.append(f"{cid}: duplicatesMeasured.count={count} but the census "
                                f"holds {duplicates} duplicate-import row(s)")
            if not str(duplicates_measured.get("measuredBy") or "").strip():
                problems.append(f"{cid}: duplicatesMeasured states no measuredBy")

    if duplicates is not None:
        claimed = sum(1 for e in components
                      if (e.get("duplicatesMeasured") or {}).get("count") is not None)
        if not claimed:
            problems.append("no component records the duplicate count the census "
                            "measured — the ledger and the census have drifted apart")

    return problems


def summarise(ledger: dict, files: set[str]) -> str:
    from collections import Counter
    components = ledger.get("components") or []
    by_status = Counter(e.get("status") for e in components)
    parts = [f"{len(components)} component(s)"]
    for status in sorted(by_status, key=lambda s: str(s)):
        parts.append(f"{by_status[status]} {status}")
    targets = [t for e in components for t in (e.get("targetPaths") or [])]
    here = sum(1 for t in targets if t in files)
    parts.append(f"target paths {here}/{len(targets)} present")
    return ", ".join(parts)


def promotable_row(ledger: dict, status: str) -> dict:
    """A row to dress up as `status` for the test.

    The self-test used to do `next(e for e in l["components"] if e["status"] ==
    "merged")`, which raised StopIteration the moment the real ledger stopped holding
    a merged row — and it stopped holding one because this guard found both of them
    overclaiming. The guard's own test died of the guard's own success, and nobody
    noticed because `check:merge` never ran `--self-test`.

    So the test promotes a row that names target paths, exactly as
    `ops/test_merge_ledger.py` has always done. A test that skipped itself because the
    defect was fixed would stop testing the rule that found it.
    """
    for entry in ledger.get("components") or []:
        if entry.get("status") == status:
            return entry
    for entry in ledger.get("components") or []:
        if entry.get("targetPaths"):
            entry["status"] = status
            entry.pop("presentPaths", None)
            entry.pop("missingPaths", None)
            return entry
    raise SystemExit("FAIL: no ledger row names a target path to test against")


def self_test() -> int:
    ledger = load(LEDGER)
    if ledger is None:
        print("FAIL: config/merge-ledger.json is missing")
        return 1
    files = tree_files()
    if not any((e.get("targetPaths") or []) for e in ledger.get("components") or []):
        print("FAIL: no ledger row names a target path — there is nothing to test the "
              "merge rule against, and a self-test that runs nothing has verified nothing")
        return 1
    if check(ledger, files, full_tree=True):
        print("FAIL: the real ledger already fails its own guard — fix the tree before "
              "testing the guard")
        for p in check(ledger, files, full_tree=True):
            print("  -", p)
        return 1

    def case_merged_missing(l):
        row = promotable_row(l, "merged")
        row["targetPaths"] = list(row.get("targetPaths") or []) + [
            "ops/definitely-not-here.py"]

    def case_unknown_status(l):
        l["components"][0]["status"] = "kind-of-merged"

    def case_partial_loose(l):
        row = promotable_row(l, "partially-merged")
        row["targetPaths"] = list(row.get("targetPaths") or ["ops/never-here.py"])
        row["presentPaths"] = [p for p in row["targetPaths"] if p]
        row["missingPaths"] = []

    def case_duplicate_count(l):
        row = next((e for e in l["components"] if e.get("duplicatesMeasured")), None)
        if row is None:
            row = promotable_row(l, "merged")
            row["duplicatesMeasured"] = {"count": 0, "measuredBy": "self-test fixture"}
        row["duplicatesMeasured"]["count"] = 19

    def case_source_split(l):
        row = next((e for e in l["components"] if e.get("sourceCount")), None)
        if row is None:
            row = promotable_row(l, "merged")
            row["sourceCount"] = {"readableVerified": 1, "unreadableSameName": 1,
                                  "foldersOnRecord": 2, "measuredBy": "self-test fixture"}
        row["sourceCount"]["readableVerified"] = (
            row["sourceCount"].get("readableVerified", 0) + 3)

    def case_promoted_row_really_changes(l):
        # Two lesson this session keeps teaching: a mutation that does not change what
        # the check reads is not a test. Promoting a row must actually change its
        # status, or every case below passes for the wrong reason.
        row = promotable_row(l, "merged")
        assert row["status"] == "merged", "promotion did not take"

    cases = [
        ("a promoted row is really promoted", case_promoted_row_really_changes),
        ("a merged row with a missing file is refused", case_merged_missing),
        ("an undefined status is refused", case_unknown_status),
        ("a partial merge described loosely is refused", case_partial_loose),
        ("a duplicate count that disagrees with the census is refused", case_duplicate_count),
        ("a source split that does not add up is refused", case_source_split),
    ]
    failures = 0
    for name, mutate in cases:
        copy_ledger = copy.deepcopy(ledger)
        mutate(copy_ledger)
        problems = check(copy_ledger, files, full_tree=True)
        if problems:
            print(f"  PASS  self-test: {name} -> {problems[0][:100]}")
        else:
            print(f"  FAIL  self-test: {name} -> the check did not notice")
            failures += 1
    return 1 if failures else 0


def main(argv: list[str]) -> int:
    full_tree = "--full-tree" in argv
    if "--self-test" in argv:
        code = self_test()
        if code:
            return code

    ledger = load(LEDGER)
    if ledger is None:
        print("FAIL: config/merge-ledger.json is missing — the merge record cannot be "
              "checked without it")
        return 1
    if not CENSUS.is_file():
        print(f"FAIL: {CENSUS.relative_to(ROOT)} is missing — the ledger's duplicate "
              "counts have nothing to agree with")
        return 1

    files = tree_files()
    problems = check(ledger, files, full_tree=full_tree)

    print("merge ledger — every claim against the checkout")
    print("-" * 58)
    print(summarise(ledger, files))
    if problems:
        print(f"\nFAIL: {len(problems)} problem(s)")
        for p in problems:
            print("  -", p)
        return 1
    print("[PASS] every status is one the ledger defines")
    print("[PASS] every merged row's target paths are all present")
    print("[PASS] every partial merge states exactly which paths arrived")
    print("[PASS] duplicate counts equal the census's duplicate-import rows")
    print("[PASS] every source split adds up to its declared folders")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
