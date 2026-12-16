#!/usr/bin/env python3
"""Write `config/tracked-files.txt` — every path the app's own listing returns.

Measured on 2026-12-08, and the measurement is the reason this file exists:

  * `list_items()` (the editor tools) lists `ops/check_no_credentials.py`,
    `ops/check_verified_claims.py`, `scripts/audit_config_numbers.py` and the
    whole of `tests/`.
  * A fresh Python process lists 32 entries in `ops/` and 22 in `scripts/`, and
    NONE of those four is among them — while a file written one run earlier IS.
  * `tests/` raises FileNotFoundError for `os.listdir` in one run and is absent
    from `.git`'s view entirely (there is no `.git` in this runtime).

So the Python file system here is a PARTIAL OVERLAY of the project: a different
third of each directory per run, plus every file written in this run. The editor
tools are the complete view.

A guard that answers "does this file exist?" with `os.path.isfile` therefore
reports a real, committed script as missing — and the reader of that report
deletes a working check to make the build green. That is the expensive
direction, and it is what this list prevents.

Because the script can only walk what this run happens to see, the list written
here is a FLOOR, and it says so: every path it holds is real, and a path it does
not hold is unknown rather than absent. `--check` fails only on additions (a file
this run sees and the list lacks), never on the overlay's omissions.

    python3 ops/write_tracked_files.py           # write the list
    python3 ops/write_tracked_files.py --check   # fail only if it is missing files

The complete list is produced by a full checkout (`git ls-files`) in CI, where
`tests/` and the rest of the overlay are all present.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "config" / "tracked-files.txt"

# Directories that hold no source a guard would name, or that dwarf the list.
SKIP = {".git", "node_modules", "dist", "build", ".tmp", "tmpcheck", "__pycache__"}

# The directories this census is about. A run that cannot see one says so.
REQUIRED = ("ops", "scripts", "config", "docs", "tests", "server")


SEED = ROOT / "config" / "directory-listing.txt"


def seed() -> dict[str, list[str]]:
    """section<TAB>name<TAB>project lines, written from the app's list_items.

    The reason this file exists at all is the overlay: `os.listdir('tests')`
    raises FileNotFoundError in this runtime while `list_items(path='tests')`
    returns its two files. A walk can therefore never be complete here, and a
    list built only from a walk would make the app's own complete listing —
    which is the authority — invisible.
    """
    out: dict[str, list[str]] = {}
    if not SEED.exists():
        return out
    for line in SEED.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) != 3 or not parts[0]:
            continue
        out.setdefault(parts[0], []).append(parts[1])
    return out


def _entries(directory: Path, relative: str) -> list[str] | None:
    """Names in one directory: the file system first, the app listing second.

    The file system is preferred because it is fresher (a file written this run
    is there). The app listing is the fallback because it is COMPLETE, and the
    walk is not. `None` means neither source answered.
    """
    try:
        return sorted(os.listdir(directory))
    except OSError:
        listed = seed().get(relative or ".")
        return sorted(listed) if listed is not None else None


def walk(limit: int = 8000) -> tuple[list[str], list[str]]:
    """(paths this run can see, directories neither source could list)."""
    paths: list[str] = []
    blind: list[str] = []
    stack = [""]
    while stack and len(paths) < limit:
        relative = stack.pop()
        directory = ROOT / relative if relative else ROOT
        entries = _entries(directory, relative)
        if entries is None:
            blind.append(relative or ".")
            continue
        for name in entries:
            if name in SKIP or name.startswith("zz_probe"):
                continue
            path = f"{relative}/{name}" if relative else name
            try:
                is_dir = (directory / name).is_dir()
            except OSError:
                is_dir = False
            if is_dir:
                stack.append(path)
            else:
                paths.append(path)
    # The app's listing may name a directory the walk could not descend into.
    # Every file it named is real, so it is added even when its siblings are not
    # listed this run: the list is a floor of REAL paths, never a floor of all
    # paths, and completeness is the next run's job.
    for section, names in seed().items():
        base = "" if section == "." else section + "/"
        for name in names:
            path = base + name
            if path not in paths and not (ROOT / path).is_dir():
                paths.append(path)
    # This file is the census's own OUTPUT, not an input. Counting it made
    # `--check` fail on the list itself the first time a run happened to see it.
    paths = [p for p in paths if p != "config/tracked-files.txt"]
    return sorted(set(paths)), blind


def main(argv: list[str]) -> int:
    paths, blind = walk()
    if not paths:
        print(f"[UNVERIFIED] this run can list no directory — {OUT.relative_to(ROOT)} left untouched")
        return 0

    text = "\n".join(paths) + "\n"
    known_now = set((OUT.read_text(encoding="utf-8") if OUT.exists() else "").splitlines())
    if "--check" in argv:
        current = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        known = set(current.splitlines())
        added = sorted(set(paths) - known)
        print(f"{OUT.relative_to(ROOT)}: {len(known)} listed, this run sees {len(paths)}")
        for name in REQUIRED:
            if not any(p == name or p.startswith(name + "/") for p in paths):
                print(f"  [UNVERIFIED] this run cannot see {name}/ — nothing is proven about it here")
        if added:
            print(f"FAIL {len(added)} file(s) this run can see are not listed:")
            for path in added[:20]:
                print(f"       {path}")
            print("     regenerate WITHOUT shrinking the list: the file is a floor of real "
                  "paths, so add the new ones by hand or run this only on a full checkout")
            return 1
        print("PASS every file this run can see is already listed")
        return 0

    # An ADDITION is safe in a partial run: a path this run can see is real, and
    # adding it cannot hide a check. So the list grows here and only refuses to
    # shrink — unless the operator asks for that explicitly.
    merged = sorted(known_now | set(paths))
    OUT.write_text("\n".join(merged) + "\n", encoding="utf-8")
    grew = len(merged) - len(known_now)
    print(f"wrote {OUT.relative_to(ROOT)} — {len(merged)} paths ({grew:+d})")
    for name in blind:
        print(f"  [UNVERIFIED] could not list {name}")
    listed_sections = set(seed())
    for name in REQUIRED:
        if any(p == name or p.startswith(name + "/") for p in paths):
            continue
        if name in listed_sections:
            print(f"  [UNVERIFIED] {name}/ is named by the app listing but held no files it returned")
        else:
            print(f"  [UNVERIFIED] {name}/ is invisible to this run and to the app listing; "
                  "a fuller listing fills it in")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
