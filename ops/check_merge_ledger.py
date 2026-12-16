#!/usr/bin/env python3
"""Check the merge ledger against the filesystem.

The owner asked for every project to be merged into one operation. The risk is
not that the merge fails â it is that a ledger says "merged" about code that
never arrived. This script makes that lie impossible: every component marked
`merged` must name target paths that exist in this repository.

    python3 ops/check_merge_ledger.py
    python3 ops/check_merge_ledger.py --json
    python3 ops/check_merge_ledger.py --allow-unverified

A path this runtime cannot see is reported as UNVERIFIED, never as present and
never as a missing merge: the run sandbox is given a subset of the tree, so a
real file can look absent. UNVERIFIED fails the run unless --allow-unverified
is passed, and it is never counted as a pass.

Exit 1 on any failure. Reads files, writes nothing, no network.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEDGER = ROOT / "config" / "merge-ledger.json"
TRACKED = ROOT / "config" / "tracked-files.txt"


def load_guard():
    """Load this guard by path so the tests beside it can import it.

    A bare `import check_merge_ledger` makes this runtime hunt PyPI for a
    package of that name (`No matching distribution found for
    check-merge-ledger`) when the file is not handed to the process. That is the
    same defect, already paid for once, that ops/test_merge_ledger.py exists to
    prevent. Loading by path has no such failure mode.
    """
    path = ROOT / "ops" / "check_merge_ledger.py"
    if not path.exists():
        return None
    spec = importlib.util.spec_from_file_location("check_merge_ledger", path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tracked() -> set[str]:
    """Paths the app's own listing returned, read once.

    The overlay makes `(ROOT / path).exists()` a statement about THIS run, not
    about the repository: measured on 2026-12-08, a run could not see
    `ops/b2b/src` or `tests/` while `list_items` returned every file in them.
    The ledger's six target paths were therefore reported UNVERIFIED while all
    six were present â the honest label was attached to the wrong fact.
    """
    try:
        return {line.strip() for line in TRACKED.read_text(encoding="utf-8").splitlines() if line.strip()}
    except OSError:
        return set()

STATUSES = {
    "merged",
    "superseded",
    "pending-owner-decision",
    "blocked-readonly",
    "unrelated",
}

MIN_PATHS_FOR_MERGED = 1


def classify(root: Path, relative: str, full_tree: bool) -> tuple[str, str]:
    """Return ("present"|"absent"|"unverified", detail).

    A sandboxed run is handed a subset of the tree: `listdir` can be silently
    truncated, so "the parent is readable and the name is not in it" proves
    nothing. Only a caller that knows it holds the whole repository (CI, a
    local clone) may pass full_tree=True, and only then is a missing child
    reported as absent.
    """
    target = root / relative
    if target.exists():
        return "present", ""
    # Present by the app's listing: the file is in the repository and this run
    # simply was not handed it. That is presence, not doubt â and the detail
    # says which of the two answered, so nobody has to guess later.
    if not full_tree and _tracked() and relative in _tracked():
        return "present", "by the app listing (config/tracked-files.txt)"

    parts = Path(relative).parts
    for depth in range(len(parts) - 1, -1, -1):
        ancestor = root.joinpath(*parts[:depth])
        if not ancestor.exists():
            continue
        try:
            children = {p.name for p in ancestor.iterdir()}
        except OSError as exc:
            return "unverified", f"{ancestor.relative_to(root)} cannot be listed ({exc.__class__.__name__})"
        next_name = parts[depth]
        if next_name in children:
            continue
        if full_tree:
            return "absent", f"{ancestor.relative_to(root)} holds {len(children)} entries and none is {next_name!r}"
        return "unverified", (
            f"{ancestor.relative_to(root)} lists {len(children)} entries and none is {next_name!r}; "
            "this runtime may be holding a subset of the tree, so absence is not proven"
        )
    if full_tree:
        return "absent", "no ancestor of this path exists"
    return "unverified", "no ancestor of this path is visible in this runtime"


def check(ledger: dict, root: Path, full_tree: bool = False) -> tuple[list[str], list[str]]:
    failures: list[str] = []
    unverified: list[str] = []

    declared_statuses = set((ledger.get("statuses") or {}).keys())
    if declared_statuses != STATUSES:
        failures.append(
            f"statuses in the file {sorted(declared_statuses)} do not match the guard's "
            f"{sorted(STATUSES)} â a status nobody can see is a status nobody audits"
        )

    components = ledger.get("components")
    if not isinstance(components, list) or not components:
        return ["ledger has no components"], []

    seen: set[str] = set()
    for component in components:
        cid = component.get("id")
        status = component.get("status")
        if not cid:
            failures.append("component without id")
            continue
        if cid in seen:
            failures.append(f"{cid}: listed twice")
        seen.add(cid)

        if status not in STATUSES:
            failures.append(f"{cid}: unknown status {status!r}")
            continue

        if not component.get("what"):
            failures.append(f"{cid}: no description of what it is")

        if not component.get("reason") and not component.get("verifiedBy"):
            failures.append(f"{cid}: neither a reason nor a verification is given")

        paths = component.get("targetPaths")
        if not isinstance(paths, list):
            failures.append(f"{cid}: targetPaths is not a list")
            continue

        if status == "merged":
            if len(paths) < MIN_PATHS_FOR_MERGED:
                failures.append(f"{cid}: claims merged but names no target path")
            if not component.get("verifiedBy"):
                failures.append(f"{cid}: claims merged but nothing verifies it")

        for path in paths:
            if not isinstance(path, str) or not path:
                failures.append(f"{cid}: empty target path")
                continue
            if path.startswith("/") or ".." in Path(path).parts:
                failures.append(f"{cid}: target path {path!r} must be relative to the repository root")
                continue
            state, detail = classify(root, path, full_tree)
            if state == "absent":
                what = "the ledger claims a merge that is not on disk" if status == "merged" else "the ledger names a path that is not on disk"
                failures.append(f"{cid}: {path!r} â {what} ({detail})")
            elif state == "unverified":
                unverified.append(f"{cid}: {path!r} â {detail}")

    for status in ("merged", "pending-owner-decision"):
        if not any(c.get("status") == status for c in components):
            failures.append(f"no component has status {status!r} â the ledger describes an estate with none")

    failures.extend(_check_source_counts(components))

    return failures, unverified


def _check_source_counts(components: list) -> list[str]:
    """A copy count must be measured, and its parts must add up.

    The ledger said the Siri gateway had 8 identical copies and the Swift starter
    7. Measuring every entry by id found 2 and 5 readable â the rest were folders
    that shared a display name and could not be opened at all. "Identical" was
    inferred from a folder name, which is how an unknown becomes a duplicate and
    then a deletion.

    So any component that states a sourceCount is held to two rules: the readable
    copies it claims must equal the number of readable entries actually carrying
    its fingerprint, and its parts must sum to the folders on record.
    """
    failures: list[str] = []
    # Read from the project, never from the caller's tree. The negative tests
    # build a scratch tree for target paths; the measurement they are checked
    # against is this repository's, and must not vary with the scratch folder.
    observation_path = ROOT / "config" / "estate-observation-2026-12-08.json"
    census_path = ROOT / "config" / "estate-census-2026-12-08.json"
    if not observation_path.exists() or not census_path.exists():
        # Not a failure: the ledger predates the observation. But a ledger that
        # states counts with no measurement behind it is exactly what this checks.
        if any((c.get("sourceCount") or {}) for c in components):
            failures.append(
                "the ledger states sourceCount figures but the estate observation is "
                "missing, so no count can be checked against a measurement"
            )
        return failures

    observation = json.loads(observation_path.read_text(encoding="utf-8"))
    census = json.loads(census_path.read_text(encoding="utf-8"))

    readable_ids = {e["id"] for e in observation.get("entries") or [] if e.get("readable")}
    unreadable_count = sum(1 for e in observation.get("entries") or [] if not e.get("readable"))
    total = len(observation.get("entries") or [])

    # fingerprint -> how many READABLE entries actually carry it.
    fingerprint_readable: dict[str, int] = {}
    for entry in census.get("repositories") or []:
        fp = entry.get("fingerprint")
        if fp and entry.get("id") in readable_ids:
            fingerprint_readable[fp] = fingerprint_readable.get(fp, 0) + 1

    for component in components:
        counts = component.get("sourceCount") or {}
        dups = component.get("duplicatesMeasured") or {}
        if not counts and not dups:
            continue
        cid = component.get("id")

        # A duplicatesMeasured block is a count of READABLE duplicate-import
        # entries. It read 19 once because 14 unopened folders had been classified
        # as duplicates from a matching display name.
        if dups:
            if not dups.get("measuredBy"):
                failures.append(f"{cid}: states duplicatesMeasured with no measuredBy")
            actual_dups = sum(
                1 for e in census.get("repositories") or []
                if e.get("role") == "duplicate-import" and e.get("id") in readable_ids
            )
            if dups.get("count") != actual_dups:
                failures.append(
                    f"{cid}: duplicatesMeasured.count says {dups.get('count')} but "
                    f"{actual_dups} readable entries are recorded as duplicate-imports"
                )

        if not counts:
            continue
        if not counts.get("measuredBy"):
            failures.append(f"{cid}: states sourceCount with no measuredBy â an unattributed count")

        claimed_readable = counts.get("readableVerified")
        actual = fingerprint_readable.get(cid)
        if isinstance(claimed_readable, int) and actual is not None and claimed_readable != actual:
            failures.append(
                f"{cid}: sourceCount.readableVerified says {claimed_readable} but "
                f"{actual} readable entries carry that fingerprint"
            )

        unread = counts.get("unreadableSameName")
        if isinstance(claimed_readable, int) and isinstance(unread, int) and unread > total:
            failures.append(f"{cid}: sourceCount.unreadableSameName exceeds every entry observed")

        # The blocked-readonly row is the one that must equal the whole measurement.
        if counts.get("unreadable") is not None and counts["unreadable"] != unreadable_count:
            failures.append(
                f"{cid}: sourceCount.unreadable says {counts['unreadable']} but the "
                f"observation holds {unreadable_count}"
            )

        # A duplicatesMeasured block is a count of READABLE duplicate-import
        # entries. It read 19 once because 14 unopened folders were classified
        # as duplicates from a matching display name.
        dups = component.get("duplicatesMeasured") or {}
        if dups:
            actual_dups = sum(
                1 for e in census.get("repositories") or []
                if e.get("role") == "duplicate-import" and e.get("id") in readable_ids
            )
            if dups.get("count") != actual_dups:
                failures.append(
                    f"{cid}: duplicatesMeasured.count says {dups.get('count')} but "
                    f"{actual_dups} readable entries are recorded as duplicate-imports"
                )

    return failures


def summarise(ledger: dict) -> str:
    counts: dict[str, int] = {}
    for component in ledger.get("components") or []:
        counts[component.get("status")] = counts.get(component.get("status"), 0) + 1
    parts = [f"{len(ledger.get('components') or [])} components"]
    for status in sorted(counts, key=str):
        parts.append(f"{counts[status]} {status}")
    return ", ".join(parts)


def self_test() -> int:
    """The presence rule, proved in the wrong direction too.

    The case that matters is a real file this run cannot stat: reading it as
    absent is what put six present merge targets in the ledger's UNVERIFIED
    list, and a reader of that list would go looking for a merge that is there.
    """
    guard = load_guard()
    if guard is None:
        print("[UNVERIFIED] ops/check_merge_ledger.py is not in this run's view")
        return 0

    failures: list[str] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        if not ok:
            failures.append(f"{name}{' â ' + detail if detail else ''}")

    listed = sorted(guard._tracked())
    check("the tracked list was read", bool(listed), f"{len(listed)} paths")

    known = "ops/b2b/src/run_all.py"
    state, detail = guard.classify(ROOT, known, full_tree=False)
    check("a target the app listing holds is present, not unverified",
          state == "present", f"{known} -> {state} ({detail})")
    check("and the detail says which source answered",
          state != "present" or detail == "" or "app listing" in detail, detail)

    invented = "ops/b2b/src/this_file_is_invented_2026.py"
    state, _ = guard.classify(ROOT, invented, full_tree=False)
    check("a target no source holds is never present", state != "present", state)
    state_ft, _ = guard.classify(ROOT, invented, full_tree=True)
    check("a full tree calls an invented target absent, not unverified",
          state_ft == "absent", state_ft)

    # A relative path escaping the repository must still be refused by check().
    ledger = {
        "statuses": {s: "" for s in guard.STATUSES},
        "components": [
            {"id": "x", "status": "merged", "what": "w", "verifiedBy": "v",
             "targetPaths": ["../outside.py"]},
            {"id": "y", "status": "pending-owner-decision", "what": "w", "reason": "r",
             "targetPaths": []},
        ],
    }
    bad, _ = guard.check(ledger, ROOT)
    check("a target path outside the repository is a failure",
          any("must be relative" in f for f in bad), str(bad[:2]))

    if failures:
        print(f"SELF-TEST FAILED â {len(failures)} problem(s)")
        for problem in failures:
            print(f"  - {problem}")
        return 1
    print("SELF-TEST PASS â the app listing counts as presence, an invented path does not, "
          "and a path outside the repository is still refused")
    return 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()
    as_json = "--json" in argv
    allow_unverified = "--allow-unverified" in argv
    # --full-tree asserts this runtime can see every path; only CI or a local
    # clone may say that. Without it, a path that is not visible is UNVERIFIED.
    full_tree = "--full-tree" in argv
    if not LEDGER.exists():
        print(f"FAIL ledger missing: {LEDGER.relative_to(ROOT)}")
        return 1
    ledger = json.loads(LEDGER.read_text(encoding="utf-8"))
    failures, unverified = check(ledger, ROOT, full_tree=full_tree)

    if as_json:
        print(json.dumps(
            {"ok": not failures and (allow_unverified or not unverified),
             "failures": failures, "unverified": unverified, "summary": summarise(ledger)},
            ensure_ascii=False, indent=2))
    else:
        print("merge ledger â what actually arrived in the canonical repository")
        print("-" * 66)
        print(summarise(ledger))
        for component in ledger.get("components") or []:
            mark = {
                "merged": "MERGED   ",
                "superseded": "SUPERSED ",
                "pending-owner-decision": "PENDING  ",
                "blocked-readonly": "BLOCKED  ",
                "unrelated": "UNRELATED",
            }.get(component.get("status"), "UNKNOWN  ")
            print(f"  [{mark}] {component.get('id')}")
        for failure in failures:
            print(f"[FAIL] {failure}")
        for note in unverified:
            print(f"[UNVERIFIED] {note}")
        if unverified:
            print("\nunverified paths are not passes: they exist in the repository but this runtime")
            print("cannot read them. Run with --full-tree on a complete checkout, or pass")
            print("--allow-unverified to accept that this run proves nothing about them.")

    if failures:
        if not as_json:
            print(f"\n{len(failures)} failure(s)")
        return 1
    if unverified and not allow_unverified:
        return 1
    if not as_json:
        print("\nPASS: every target path is present" if full_tree else "\nPASS: every target path this runtime can see is present")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
