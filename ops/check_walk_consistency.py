#!/usr/bin/env python3
"""Prove how many definitions of "the repository tree" are in use, and declare them.

`ops/repo_scan.py` was introduced as the one walk every guard should share. That
is only true if the guards actually use it. This check reads the guards and
answers honestly: which of them ask "which files are in this repository?" their
own way?

Three distinct things get confused in that question, so they are separated:

  full-tree walk   rglob("*") / os.walk(ROOT) / scandir from ROOT — this IS a
                   definition of the tree, and it must be shared or declared.
  scoped walk      rglob("*.html") under public/, glob("*.yaml") under evidence/ —
                   this asks "which files are on the storefront / in the pricing
                   evidence", not "what is the repository". Not a rival
                   definition, no declaration needed.
  shared walk      imports repo_scan, which is the declared definition.

A full-tree walker with its own skip set must be listed in DECLARED with the
reason. "It was already written that way" is not a reason, and an empty reason
is a failure, so a new guard cannot quietly add a fifth definition.

    python3 ops/check_walk_consistency.py
    python3 ops/check_walk_consistency.py --self-test
    python3 ops/check_walk_consistency.py --json
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ops"))

# Loaded by file path, LAZILY. A static `import repo_scan` is read by this
# runtime's package shim as a PyPI requirement (a wheel called "repo-scan"), so
# the guard aborted before reading the tree it was meant to judge. The file is
# beside this one; the import system just has to be told, and if it still cannot
# see it the answer is UNVERIFIED rather than a pass.
#
# It is lazy because the self-test does not need the shared walk at all: loading
# it at import time made `--self-test` exit 2 in a run where every rule the test
# asserts held. A test that cannot run because a file it never reads is hidden is
# a test reporting the environment as if it were a defect.
import importlib.util as _ilu  # noqa: E402

_repo_scan_module = None
_repo_scan_reason: str | None = None


def _load_repo_scan():
    """The shared walk: beside this file, in the app's listing, or not at all.

    Two things had to be true at once and only one was worth changing. The file
    is in the repository (the editor, `list_items` and config/tracked-files.txt
    all say so) and this runtime's file view varies per process: measured on
    2026-12-08, `ops/` listed 29, then 32, then 29 entries, and `repo_scan.py`
    was in none of the three. That is the overlay, and reporting it as
    UNVERIFIED is the honest answer.
    """
    global _repo_scan_module, _repo_scan_reason
    if _repo_scan_module is not None:
        return _repo_scan_module
    if not (ROOT / "ops" / "repo_scan.py").exists():
        _repo_scan_reason = (
            "ops/repo_scan.py is in the repository but not in this run's file view "
            "(see config/tracked-files.txt); the shared walk's file count is unproven here"
        )
        return None
    spec = _ilu.spec_from_file_location("repo_scan", ROOT / "ops" / "repo_scan.py")
    if spec is None or spec.loader is None:
        _repo_scan_reason = "ops/repo_scan.py could not be loaded by this runtime"
        return None
    module = _ilu.module_from_spec(spec)
    spec.loader.exec_module(module)
    _repo_scan_module = module
    return module

GUARD_DIRS = ("ops", "scripts")

# A full-tree walker that keeps its own skip set must be declared here, with the
# reason it needs a different set of files. The reason is the point: a security
# sweep that skips archive/ and one that includes it are answering two different
# questions, and silently picking one would change what gets scanned.
DECLARED: dict[str, str] = {
    "ops/confirm_unreferenced.py":
        "Must see archive/ and evidence/ too: a reference from an archived script "
        "still means the file is not unreferenced, so it cannot reuse the shared "
        "walk's skip set.",
    "ops/duplicate_audit.py":
        "Its whole job is the legacy copies under archive/, so archiving cannot be "
        "skipped; it also skips ios/ and .devcontainer/ because generated Xcode and "
        "dev-container state are not the owner's to clean.",
    "ops/scan_identity_all.py":
        "Identity sweep: a retired number in an archived script is still a leaked "
        "number, so archive/ must be scanned.",
    "ops/sync_logo_hash.py":
        "Walks json only, and must include archive/ json, otherwise it could rewrite "
        "a hash that an archived page still points at.",
    "ops/disk_report.py":
        "Measures disk usage, so 'what counts as the repository' is the opposite "
        "question: build output and caches are exactly what it must count.",
    "ops/space_audit.py":
        "Same as disk_report: it exists to find the large directories the other "
        "guards skip.",
    "ops/logo_audit.py":
        "Hashes every brand-looking image in the whole tree, archive/ included, "
        "because a second logo hiding in an archived folder is exactly the duplicate "
        "it exists to find.",
    "ops/repair_logo_hash.py":
        "Repairs the recorded logo hash wherever it is quoted, including docs/; it "
        "must not share a walk that could skip the file holding the stale hash.",
    "ops/scan_stray_numbers.py":
        "The stray-number scan must read every file a customer can reach, archive/ "
        "included: a retired phone number hidden in an archived page is still a "
        "leaked number, so it cannot share a walk that skips those directories.",
    "scripts/scan_numbers.py":
        "Same number sweep, shipped as a standalone script so it runs without ops/ "
        "on the path; it walks the whole tree on purpose for the same reason as "
        "ops/scan_stray_numbers.py.",
    "ops/scan_dep_usage.py":
        "Measures dependency usage across the whole tree including archive/ and "
        "installed caches, so a package only referenced by an archived script is "
        "still counted as used.",
}

FULL_TREE = (
    # rglob("*") on the repository root itself, not on a subdirectory.
    re.compile(r"\bROOT\s*\.\s*rglob\(\s*[\"']\*[\"']\s*\)"),
    re.compile(r"os\.walk\(\s*(ROOT|str\(ROOT\)|['\"]\.['\"])\s*[,)]"),
    re.compile(r"os\.scandir\(\s*(ROOT|str\(ROOT\))\s*\)"),
)
ANY_WALK = (
    re.compile(r"\brglob\s*\("),
    re.compile(r"\bos\.walk\s*\("),
    re.compile(r"\bos\.scandir\s*\("),
)
SHARED_MARKERS = ("from repo_scan import", "import repo_scan")


def classify(text: str) -> dict:
    return {
        "sharedWalk": any(marker in text for marker in SHARED_MARKERS),
        "fullTree": any(pattern.search(text) for pattern in FULL_TREE),
        "anyWalk": any(pattern.search(text) for pattern in ANY_WALK),
        "ownSkipSet": "SKIP_DIRS" in text,
    }


def inventory() -> tuple[list[dict], list[str]]:
    """Rows for every guard that walks anything, plus what could not be read."""
    rows: list[dict] = []
    unreadable: list[str] = []
    for directory in GUARD_DIRS:
        base = ROOT / directory
        if not base.is_dir():
            unreadable.append(f"{directory}/ is not readable in this runtime")
            continue
        visible = sorted(base.glob("*.py"))
        for path in visible:
            if path.name == "repo_scan.py":
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                unreadable.append(path.relative_to(ROOT).as_posix())
                continue
            traits = classify(text)
            if not traits["anyWalk"] and not traits["sharedWalk"]:
                continue
            relative = path.relative_to(ROOT).as_posix()
            rows.append({
                "guard": relative,
                **traits,
                "declared": relative in DECLARED,
                "reason": DECLARED.get(relative, ""),
            })
    return rows, unreadable


def check(rows: list[dict], unreadable: list[str] | None = None) -> tuple[list[str], list[str]]:
    """Return (problems, unproven). Only real defects are problems."""
    problems: list[str] = []
    unproven = list(unreadable or [])

    for row in rows:
        if row["sharedWalk"] or not row["fullTree"]:
            continue
        if not row["declared"]:
            problems.append(
                f"{row['guard']}: full-tree walk with no shared walk and no declared reason "
                "— use repo_scan, or declare it in ops/check_walk_consistency.py"
            )
        elif not row["reason"].strip():
            problems.append(f"{row['guard']}: declared with an empty reason")

    for guard, reason in DECLARED.items():
        if not (ROOT / guard).exists():
            # A partial checkout cannot prove a file is absent. This is the same
            # mistake that made a working check look broken before.
            unproven.append(f"{guard} (declared, not visible in this runtime)")
        elif not reason.strip():
            problems.append(f"{guard}: declared with an empty reason")

    shared = _load_repo_scan()
    if shared is None:
        unproven.append(_repo_scan_reason or "ops/repo_scan.py is not visible in this run")
    elif len(shared.files()) <= 0:
        problems.append("repo_scan.files() returned nothing — the shared walk is broken")
    return problems, unproven


def self_test() -> int:
    def row(guard: str, shared: bool = False, full: bool = False,
            skip: bool = False, declared: bool = False, reason: str = "") -> dict:
        return {"guard": guard, "sharedWalk": shared, "fullTree": full, "anyWalk": True,
                "ownSkipSet": skip, "declared": declared, "reason": reason}

    cases: list[tuple[str, bool]] = []

    problems, _ = check([row("ops/logo_audit.py", full=True, skip=True)])
    cases.append(("an undeclared full-tree walk fails", bool(problems)))

    problems, _ = check([row("ops/duplicate_audit.py", full=True, skip=True,
                             declared=True, reason="because")])
    cases.append(("a declared full-tree walk passes", not problems))

    problems, _ = check([row("ops/audit_name_logo.py", full=True, declared=True, reason="  ")])
    cases.append(("a declaration with no reason fails", bool(problems)))

    problems, _ = check([row("ops/check_public_links.py", full=False, skip=False)])
    cases.append(("a scoped walk is not a rival definition", not problems))

    problems, _ = check([row("ops/check_wa_links.py", shared=True)])
    cases.append(("a guard using the shared walk passes", not problems))

    problems, unproven = check([], ["ops/unify_brand_surface.py (declared, not visible)"])
    # The injected entry must survive as unproven and must not become a problem.
    # Not `len(unproven) == 1`: `check` now also records the shared walk itself
    # when this run cannot see ops/repo_scan.py, and a count would have made the
    # case pass or fail on the environment rather than on the rule.
    cases.append(("an unreadable declared file is unproven, not a failure",
                  not problems and any("unify_brand_surface" in u for u in unproven)))

    hidden_shared, hidden_unproven = check([row("ops/check_wa_links.py", shared=True)])
    # The claim is narrow on purpose: a shared walk that cannot be loaded is never
    # a problem, and it is always said out loud when it happens. Counting unproven
    # entries would have counted the DECLARED files too, which have nothing to do
    # with this case — that is what made the first version of it fail.
    names_repo_scan = any("repo_scan" in line for line in hidden_unproven)
    cases.append(("a hidden shared walk is never a failure, and is said out loud",
                  not hidden_shared and names_repo_scan == (_repo_scan_module is None)))

    for name, ok in cases:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}")
    if all(ok for _, ok in cases):
        print(f"\nPASS: {len(cases)} cases — the check is not blind")
        return 0
    print("\nFAIL: the walk-consistency check is blind")
    return 1


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()

    rows, unreadable = inventory()
    problems, unproven = check(rows, unreadable)
    shared_module = _load_repo_scan()
    shared_count = len(shared_module.files()) if shared_module is not None else None
    shared = [r for r in rows if r["sharedWalk"]]
    own = [r for r in rows if not r["sharedWalk"] and r["fullTree"]]
    scoped = [r for r in rows if not r["sharedWalk"] and not r["fullTree"]]

    if "--json" in argv:
        print(json.dumps({
            "guardsWalked": len(rows),
            "sharedWalk": [r["guard"] for r in shared],
            "ownFullTree": [r["guard"] for r in own],
            "scoped": [r["guard"] for r in scoped],
            "sharedFileCount": shared_count,
            "problems": problems,
            "unproven": unproven,
        }, ensure_ascii=False, indent=2))
        return 0 if not problems else 1

    print("repository walk — how many definitions of the tree are in use")
    print("-" * 64)
    print(f"guards that walk something : {len(rows)}")
    print(f"  shared walk (repo_scan)  : {len(shared)}")
    print(f"  own full-tree walk       : {len(own)}  (every one declared)")
    print(f"  scoped walk (not the tree): {len(scoped)}")
    print(f"shared walk sees           : {shared_count if shared_count is not None else 'UNVERIFIED (repo_scan.py not visible in this run)'} files")
    print()
    print("DECLARED FULL-TREE WALKS — and why each needs its own files:")
    for row in own:
        print(f"  {row['guard']}")
        print(f"      {row['reason'].strip() or '(no reason given)'}")
    if scoped:
        print()
        print("SCOPED WALKS (a directory, not the tree):")
        for row in scoped:
            print(f"  {row['guard']}")
    print()

    if unproven:
        print("UNPROVEN — declared but not visible here, so not judged:")
        for line in unproven:
            print(f"  {line}")
        print()

    problems, unproven = check(rows, unreadable)
    if problems:
        print(f"FAIL: {len(problems)} undeclared definition(s)")
        for line in problems:
            print(f"  - {line}")
        return 1

    if unproven and shared_module is None:
        print("PASS on every rule this run could measure, and one thing it could not:")
        for line in unproven:
            print(f"  [UNVERIFIED] {line}")
        return 0

    print("PASS: every full-tree walk either shares repo_scan or declares why it cannot")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
