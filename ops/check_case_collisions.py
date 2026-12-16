#!/usr/bin/env python3
"""Fail the build when two paths differ only by letter case.

This repository is edited on iOS/macOS (case-insensitive) and built on Linux
(case-sensitive). A pair like docs/Foo.md and docs/foo.md silently overwrites
itself on the developer's device and then splits into two files in CI.

    python3 ops/check_case_collisions.py

Exit 0 = no collision. Exit 1 = at least one pair.
"""
from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
# Loaded by file path so a missing neighbour degrades to the same walk instead of
# aborting. A static `from repo_scan import entries` is read by this runtime's
# package shim as a PyPI requirement, so it tries to install a wheel named
# "repo-scan" and dies before a single path is compared — which is how a
# case-collision guard reports nothing at all.
import importlib.util as _ilu  # noqa: E402

SKIP_DIRS = {".git", "node_modules", ".pnpm-store", ".yarn", "dist", "build",
             ".next", "coverage", ".cache", ".turbo", "out", "tmp", "temp",
             "tmpcheck", "vendor", "__pycache__", ".venv", "venv"}
WALK_SOURCE = "self-contained walk"
try:
    _spec = _ilu.spec_from_file_location("repo_scan", Path(__file__).with_name("repo_scan.py"))
    if _spec is None or _spec.loader is None:
        raise ImportError("no loader")
    _mod = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
    entries = _mod.entries
    SKIP_DIRS = getattr(_mod, "SKIP_DIRS", SKIP_DIRS)
    WALK_SOURCE = "ops/repo_scan.py"
except Exception:  # noqa: BLE001 - fall back, never abort silently
    def _fallback_entries():
        for path in ROOT.rglob("*"):
            if not any(p in SKIP_DIRS for p in path.relative_to(ROOT).parts):
                yield path

    entries = _fallback_entries

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    groups: dict[str, list[str]] = defaultdict(list)
    # entries() includes directories: two folders differing only by case collide
    # exactly the same way two files do, and the old walk saw them.
    for path in entries():
        relative = path.relative_to(ROOT)
        groups[str(relative).casefold()].append(str(relative))

    collisions = {key: sorted(paths) for key, paths in groups.items() if len(paths) > 1}

    if collisions:
        print(f"FAIL: {len(collisions)} path(s) differ only by case")
        for paths in collisions.values():
            print("  " + "  ==  ".join(paths))
        return 1

    print(f"PASS: no case-only path collisions among {len(groups)} paths")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
