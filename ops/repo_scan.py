#!/usr/bin/env python3
"""One definition of "the repository tree", shared by every guard.

Six guards each used to call `ROOT.rglob("*")` and each carried its own
`SKIP_DIRS`, which is worse than the repeated `stat` calls: a different skip set
means a different tree, so two guards answering "is the repo clean?" could be
looking at different repositories. Two of them measurably did —
`scan_stray_numbers` and `check_case_collisions` saw 648 paths where the rest saw
810. A shared walk makes that disagreement impossible rather than unlikely.

The contract, which the neighbours load by file path (never as a static
`from repo_scan import ...`, because this runtime's package shim reads a literal
import as a PyPI requirement and aborts before the guard runs):

    SKIP_DIRS      the one skip set
    entries()      every path, files and directories, skip dirs applied, sorted
    files()        only files, skip dirs applied, sorted
    read_cached()  a file's text, memoised for the life of the process
    reset()        drop the cache (tests only)
    is_text()      is this a file this repository treats as text

Directories are included on purpose: two folders differing only by case collide
exactly as two files do, and a walk that hides them hid a real collision class.

    python3 ops/repo_scan.py
    python3 ops/repo_scan.py --json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# The one skip set. check_wa_links.py keeps a literal copy for the case where
# this file is invisible to the process, and its self-test compares the two — so
# this set may not drift from that literal without a test saying so.
SKIP_DIRS = frozenset({
    ".git", "node_modules", ".pnpm-store", ".yarn", "dist", "build", ".next",
    "coverage", ".cache", ".turbo", "out", "tmp", "temp", "tmpcheck",
    "vendor", "__pycache__", ".venv", "venv",
})

# What counts as text. Kept here rather than in each scanner for the same reason
# as the skip set: two different answers to "is this file text" is two different
# repositories.
TEXT_SUFFIXES = frozenset({
    ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".json", ".md", ".txt",
    ".html", ".htm", ".css", ".scss", ".py", ".yml", ".yaml", ".toml",
    ".csv", ".svg", ".xml", ".example", ".gitignore", ".env",
})

WALK_SOURCE = "ops/repo_scan.py"

_entries: list[Path] | None = None
_files: list[Path] | None = None
_reads: dict[Path, str] = {}


def _skip(relative: Path) -> bool:
    return any(part in SKIP_DIRS for part in relative.parts)


def _walk() -> None:
    """Scan the tree once and keep both views."""
    global _entries, _files
    if _entries is not None:
        return
    entries: list[Path] = []
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        try:
            relative = path.relative_to(ROOT)
        except ValueError:  # a symlink that escaped the root
            continue
        if _skip(relative):
            continue
        entries.append(path)
        if path.is_file():
            files.append(path)
    entries.sort()
    files.sort()
    _entries = entries
    _files = files


def entries() -> list[Path]:
    """Every path in the tree, directories included, sorted."""
    _walk()
    assert _entries is not None
    return list(_entries)


def files() -> list[Path]:
    """Every file in the tree, sorted. Returns a list, not a generator: callers
    test it for length and iterate it twice."""
    _walk()
    assert _files is not None
    return list(_files)


def read_cached(path: Path) -> str:
    """A file's text, read once. Decoding never raises: one undecodable byte in
    one file must not stop a guard that scans hundreds."""
    key = Path(path)
    if key not in _reads:
        _reads[key] = key.read_text(encoding="utf-8", errors="ignore")
    return _reads[key]


def is_text(path: Path) -> bool:
    return path.suffix.lower() in TEXT_SUFFIXES or path.name in TEXT_SUFFIXES


def reset() -> None:
    """Drop both caches. Tests use this; no guard calls it."""
    global _entries, _files
    _entries = None
    _files = None
    _reads.clear()


def relative(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def summary() -> dict:
    all_entries = entries()
    only_files = files()
    directories = [p for p in all_entries if p.is_dir()]
    text = [p for p in only_files if is_text(p)]
    by_top: dict[str, int] = {}
    for path in only_files:
        top = relative(path).split("/", 1)[0]
        by_top[top] = by_top.get(top, 0) + 1
    return {
        "root": str(ROOT),
        "skipDirs": sorted(SKIP_DIRS),
        "entries": len(all_entries),
        "files": len(only_files),
        "directories": len(directories),
        "textFiles": len(text),
        "topLevel": dict(sorted(by_top.items(), key=lambda kv: -kv[1])),
    }


def main(argv: list[str]) -> int:
    data = summary()
    if "--json" in argv:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return 0
    print("shared repository walk — one definition of the tree")
    print("-" * 58)
    print(f"  root        {data['root']}")
    print(f"  entries     {data['entries']}  ({data['directories']} directories)")
    print(f"  files       {data['files']}  ({data['textFiles']} text)")
    print(f"  skip dirs   {len(data['skipDirs'])}")
    print()
    print("  files by top level:")
    for name, count in list(data["topLevel"].items())[:10]:
        print(f"    {name:24} {count:>5}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
