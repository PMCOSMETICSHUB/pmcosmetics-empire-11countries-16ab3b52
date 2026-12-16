#!/usr/bin/env python3
"""Do the paths in config/tracked-files.txt still belong to this project?

`config/tracked-files.txt` was written as "the complete view" so that a guard can
name a file THIS run's flaky file view did not hand it (the partial overlay). That
only works if the list is true. It is not a walk: `ops/write_tracked_files.py`
merges and never shrinks, deliberately, because shrinking from a partial view
would delete paths that exist. The cost of that safety is that the list can carry
a path for a file that has since gone — and then a guard saying "listed but not
openable in this run" tells the user the overlay hid a file that does not exist.

So the two failure modes are separated here, and only one of them is this check's
business:

  overlay       a file inside a directory this run cannot descend into
                -> UNVERIFIED, never a failure. The app's listing decides.

  stale         a path whose top-level directory is absent from the app's
                project listing (`list_items` on the project root) -> this is
                not an overlay question at all. A directory either is in the
                project or is not, and the listing is the complete view.

The root listing is not read from disk: reading it here would give this run's
partial view, which is exactly the answer that cannot be trusted. It was taken
from `list_items` on 2026-12-09 and is recorded in ROOT_ENTRIES below with its
date, so a disagreement is visible and re-taking it is one tool call — not a
silent pass.

    python3 ops/check_tracked_paths.py
    python3 ops/check_tracked_paths.py --json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TRACKED = ROOT / "config" / "tracked-files.txt"

# From `list_items` on the project root, 2026-12-09. Directories only: a stale
# directory is provable (the listing is complete), a stale file inside a present
# directory is not, because this run may simply not see it.
#
# `archive` was in this set's first draft as ABSENT, and that was the guard doing
# its job: at the time the listing really did not hold it and `git status`
# showed 227 of its files deleted. They were restored from the last commit, the
# listing was taken again, and `archive` belongs to the project again. The entry
# is kept current here rather than derived from the run, because a run's own
# view is the thing that cannot be trusted in the first place.
LISTED_ON = "2026-12-09 (re-taken after archive/ was restored)"
ROOT_DIRS = {
    ".git", ".devcontainer", ".github", "api", "app", "archive", "build",
    "config", "data", "deployment", "design-system", "dist", "docs",
    "evidence", "examples", "hackathon", "ios", "ops", "public", "reports",
    "schemas", "scripts", "server", "src", "tests", "tools",
}


def read_tracked() -> list[str]:
    try:
        lines = TRACKED.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


def classify(paths: list[str]) -> tuple[dict[str, int], list[str], list[str]]:
    """Count paths per top-level directory, and name the provably stale ones.

    Returns (directories, stale, rootFiles). A top-level entry with no slash is a
    FILE at the repository root, and the question "is this directory listed?" does
    not apply to it. The first version asked anyway and printed `.env.example/`,
    `README.md/`, `package.json/` as directories the project does not have — seven
    lines of false alarm surrounding the one real finding. A guard that cries
    wolf on `.gitignore` gets its real finding ignored.
    """
    by_dir: dict[str, int] = {}
    stale: list[str] = []
    root_files: list[str] = []
    for path in paths:
        if "/" not in path:
            if path not in ROOT_DIRS:
                root_files.append(path)
            continue
        top = path.split("/", 1)[0]
        by_dir[top] = by_dir.get(top, 0) + 1
        if top not in ROOT_DIRS:
            stale.append(path)
    return by_dir, stale, root_files


def main(argv: list[str]) -> int:
    paths = read_tracked()
    if not paths:
        print("[UNVERIFIED] config/tracked-files.txt is empty or unreadable in this run")
        return 0

    by_dir, stale, root_files = classify(paths)

    if "--json" in argv:
        print(json.dumps({
            "trackedPaths": len(paths),
            "listedOn": LISTED_ON,
            "byTopLevelDirectory": by_dir,
            "rootFiles": sorted(root_files),
            "provablyStale": stale,
        }, ensure_ascii=False, indent=2))
        return 0 if not stale else 1

    print("config/tracked-files.txt — do its paths still belong to this project?")
    print("-" * 66)
    print(f"tracked paths            : {len(paths)}")
    print(f"root listing taken       : {LISTED_ON} (list_items, the complete view)")
    print(f"directories covered      : {len(by_dir)}")
    print(f"files at the root        : {len(root_files)} (not judged here)")

    missing_dirs = sorted(top for top in by_dir if top not in ROOT_DIRS)
    if missing_dirs:
        print()
        print("DIRECTORIES THE LIST NAMES BUT THE PROJECT LISTING DOES NOT HOLD:")
        for top in missing_dirs:
            print(f"  {top}/  — {by_dir[top]} path(s)")

    if stale:
        print()
        print(f"PROVABLY STALE: {len(stale)} path(s) under a directory the project does not have")
        for path in stale[:20]:
            print(f"  {path}")
        if len(stale) > 20:
            print(f"  … and {len(stale) - 20} more")
        print()
        print("This is not the overlay. A guard that reports these as 'hidden from this")
        print("run' would be telling the owner a file exists when the project has no")
        print("such directory; the honest verdict for them is that they are gone — and")
        print("`git status` is the thing that says whether they are still recoverable.")
        return 1

    print()
    print("PASS: every tracked path sits under a directory the project listing holds")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
