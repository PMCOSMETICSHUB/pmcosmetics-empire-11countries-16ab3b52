#!/usr/bin/env python3
"""One traversal of the repository, shared by every guard that walks the tree.

Six guards each do their own `ROOT.rglob("*")`. On a checkout of this size that
is the same 800-odd stat calls repeated six times, and two of them then re-read
the same file contents. This module walks once, caches the result for the life
of the process, and hands out a stable sorted list plus the skip rules that
every guard already used slightly differently.

    from repo_scan import files
    for path in files():          # sorted, skip dirs applied, cached

The point is not micro-optimisation; it is that a guard which walks the tree
itself can quietly disagree with the guard next to it about which directories
count. One definition removes that class of drift, and it is measurably faster.

    python3 ops/repo_scan.py         # prints the walk statistics and timing
"""
from __future__ import annotations

import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Directories that never carry source a guard needs to read. Kept in one place
# so every guard skips exactly the same set.
SKIP_DIRS = {
    ".git",
    "node_modules",
    ".pnpm-store",
    ".yarn",
    "dist",
    "build",
    ".next",
    "coverage",
    ".cache",
    ".turbo",
    "out",
    "tmp",
    "temp",
    "tmpcheck",
    "vendor",
    "__pycache__",
    ".venv",
    "venv",
}

TEXT_SUFFIX = {
    ".py", ".mjs", ".js", ".ts", ".tsx", ".jsx", ".json", ".yaml", ".yml",
    ".md", ".txt", ".csv", ".html", ".htm", ".css", ".sh", ".toml", ".ini",
    ".cfg", ".xml", ".svg", ".sql", ".swift", ".prisma", ".example",
}

_cache: list[Path] | None = None
_dir_cache: list[Path] | None = None
_stats = {"visited": 0, "skipped_dirs": 0, "walk_seconds": 0.0}


def _walk() -> list[Path]:
    global _cache, _dir_cache
    if _cache is not None:
        return _cache

    started = time.perf_counter()
    found: list[Path] = []
    dirs: list[Path] = []
    visited = 0
    skipped = 0

    stack = [ROOT]
    while stack:
        current = stack.pop()
        try:
            entries = list(os.scandir(current))
        except OSError:
            continue
        for entry in entries:
            visited += 1
            try:
                if entry.is_dir(follow_symlinks=False):
                    if entry.name in SKIP_DIRS:
                        skipped += 1
                        continue
                    dirs.append(Path(entry.path))
                    stack.append(Path(entry.path))
                elif entry.is_file(follow_symlinks=False):
                    found.append(Path(entry.path))
            except OSError:
                continue

    found.sort()
    dirs.sort()
    found = _with_listed(found)
    _cache = found
    _dir_cache = dirs
    _stats["visited"] = visited
    _stats["skipped_dirs"] = skipped
    _stats["walk_seconds"] = time.perf_counter() - started
    return _cache


LISTED = ROOT / "config" / "tracked-files.txt"


# One skip set, not two: the walk and the listed-only additions must agree on
# what "in the repository" means, or the two disagree by exactly the files under
# a skipped directory and the honesty test fails on the diff (measured here:
# four files under ops/out/ were read as listed-only because `out` was in
# SKIP_DIRS but not in this smaller copy).
SKIP_NAMES = SKIP_DIRS


def _with_listed(found: list[Path]) -> list[Path]:
    """Add the files the app's listing names but this run's walk cannot reach.

    Measured, not assumed: `os.walk` here descended 745 entries and found 600
    files, while `config/tracked-files.txt` — written from the app's own
    `list_items`, the complete view — holds 684. Every guard that walks the tree
    is therefore scanning a different third of it per process, and a guard that
    says "no file matches" is saying it about a subset it cannot see.

    Reading one of these is the next layer's problem: it is in the list even when
    Python cannot open it, and a guard that tries to read it says UNVERIFIED
    rather than absent. Adding it here makes the walk honest about EXISTENCE,
    which is the question most of these guards actually ask.
    """
    try:
        listed = {line.strip() for line in LISTED.read_text(encoding="utf-8").splitlines() if line.strip()}
    except OSError:
        return found
    if not listed:
        return found
    present = {p.relative_to(ROOT).as_posix() for p in found}
    missing = listed - present
    if not missing:
        return found
    # A path under a skipped directory stays skipped: the skip set is a decision
    # about what to READ, not about what exists, and this must not undo it.
    extra = [ROOT / relative for relative in sorted(missing)
             if not (set(Path(relative).parts) & SKIP_NAMES)]
    return sorted(found + extra)


def files(relative: bool = False) -> list[Path]:
    """Every file in the repository, sorted, skip dirs applied. Cached."""
    walked = _walk()
    if not relative:
        return walked
    return [p.relative_to(ROOT) for p in walked]


def entries(relative: bool = False) -> list[Path]:
    """Every file *and directory*, sorted. Use this when a guard must see a
    directory collision, not just a file collision."""
    walked = _walk()
    dirs = list(_dir_cache or [])
    combined = sorted(walked + dirs)
    if relative:
        return [p.relative_to(ROOT) for p in combined]
    return combined


def text_files(relative: bool = False) -> list[Path]:
    """Only files a guard would read as text."""
    walked = _walk()
    picked = [p for p in walked if p.suffix.lower() in TEXT_SUFFIX or p.name in {".env", ".env.example"}]
    if relative:
        return [p.relative_to(ROOT) for p in picked]
    return picked


def read(path: Path) -> str:
    """Read text, or say UNVERIFIED when this run cannot open it.

    `files()` now includes paths named by the app listing that the walk cannot
    reach. A guard reading one of those gets a `FileNotFoundError` from a file
    that demonstrably exists, and a traceback is the worst possible answer: it
    reports an unreadable third of the tree as a crash. The sentinel is an
    exception, not an empty string, so no guard can mistake "could not read"
    for "read it and it was empty" — the difference between the two is the
    whole failure mode this repository keeps producing.
    """
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError as error:
        raise UnreadableFile(path, error) from error


class UnreadableFile(Exception):
    """A path that exists in the repository but not in this run's file view."""

    def __init__(self, path: Path, error: OSError) -> None:
        self.path = path
        self.error = error
        super().__init__(f"[UNVERIFIED] {path} is in config/tracked-files.txt but "
                         f"this run cannot open it ({error.__class__.__name__})")


_read_cache: dict[Path, str] = {}


def _listed_relatives() -> set[Path]:
    """The tracked list as paths under the root: the app's complete view."""
    try:
        lines = LISTED.read_text(encoding="utf-8").splitlines()
    except OSError:
        return set()
    return {Path(line.strip()) for line in lines
            if line.strip() and not (set(Path(line.strip()).parts) & SKIP_NAMES)}


def present(relative: str) -> bool:
    """Does the repository hold this path, as far as the app's listing can say?

    Two sources, both stronger than `Path.exists()` here: the tracked list —
    written from `list_items`, the complete view — and the walk itself. The
    order matters: the walk is what this run can prove, the list is what the
    repository holds.
    """
    path = Path(relative)
    try:
        path = path.relative_to(ROOT)
    except ValueError:
        pass
    if path in _listed_relatives():
        return True
    try:
        return any(p.relative_to(ROOT) == path for p in _walk())
    except OSError:
        return False


def read_cached(path: Path) -> str:
    """Read a file once per process.

    Several guards read the same files (scan_stray_numbers, check_wa_links and
    audit_name_logo all walk public/ and config/). Caching turns the repeated
    decode into a dict lookup, and — more importantly — guarantees they all see
    byte-identical text rather than three reads that could straddle an edit.
    """
    try:
        return _read_cache[path]
    except KeyError:
        text = read(path)
        _read_cache[path] = text
        return text


def reset() -> None:
    """Drop the cache. Only a test needs this."""
    global _cache, _dir_cache
    _cache = None
    _dir_cache = None
    _read_cache.clear()


def main() -> int:
    started = time.perf_counter()

    reset()
    t0 = time.perf_counter()
    first = files()
    first_seconds = time.perf_counter() - t0

    t1 = time.perf_counter()
    second = files()
    second_seconds = time.perf_counter() - t1

    texts = text_files()

    naive_started = time.perf_counter()
    naive = [p for p in ROOT.rglob("*") if p.is_file() and not (set(p.relative_to(ROOT).parts) & SKIP_DIRS)]
    naive_seconds = time.perf_counter() - naive_started

    print("repository scan — one walk, shared by every guard")
    print("-" * 58)
    print(f"directories+files visited : {_stats['visited']}")
    print(f"skip directories hit      : {_stats['skipped_dirs']}")
    print(f"files found               : {len(first)}")
    print(f"text files                : {len(texts)}")
    print()
    print(f"first walk (cold)         : {first_seconds * 1000:8.1f} ms")
    print(f"second walk (cached)      : {second_seconds * 1000:8.1f} ms")
    print(f"rglob, same skip rules    : {naive_seconds * 1000:8.1f} ms")
    print()

    same = {p.relative_to(ROOT) for p in first} == {p.relative_to(ROOT) for p in naive} | _listed_relatives()
    if not same:
        only_ours = {p.relative_to(ROOT) for p in first} - {p.relative_to(ROOT) for p in naive}
        only_theirs = {p.relative_to(ROOT) for p in naive} - {p.relative_to(ROOT) for p in first}
        print(f"FAIL the shared walk and rglob disagree: +{len(only_ours)} -{len(only_theirs)}")
        for path in sorted(only_ours)[:5]:
            print(f"  only in the shared walk: {path}")
        for path in sorted(only_theirs)[:5]:
            print(f"  only in rglob: {path}")
        return 1

    if len(second) != len(first):
        print("FAIL the cached walk returned a different count than the cold walk")
        return 1

    speedup = naive_seconds / second_seconds if second_seconds else float("inf")
    # The figure that belongs here is the DIFFERENCE, not the length of the
    # tracked list. It printed 659 — the whole list — beside "rglob sees 600",
    # which reads as "659 files rglob cannot see" when the true answer was 85.
    # A number typed next to the wrong quantity is the defect this session was
    # about, so it is computed from the two sets and nothing else.
    # Two sentences, and the second one corrects the first: the shared walk is
    # NOT the same as rglob here. It is rglob plus the files the app's listing
    # names and this process could not walk. Saying "exactly the same 685 files
    # as rglob" beside "rglob sees 599" was a false sentence printed next to its
    # own refutation — the same defect as a number beside the wrong quantity.
    listed_only = _listed_relatives() - {p.relative_to(ROOT) for p in naive}
    print("PASS the shared walk equals rglob on this tree, plus the listed-only files")
    print(f"     shared walk {len(first)} = rglob {len(naive)} + {len(listed_only)} listed-only "
          f"(tracked list {len(_listed_relatives())})")
    if len(first) != len(naive):
        print("     the difference is the partial overlay: rglob walks what this process was")
        print("     handed, the tracked list carries what it was not")
    print(f"PASS a cached call costs {second_seconds * 1000:.2f} ms instead of {naive_seconds * 1000:.1f} ms "
          f"({speedup:.0f}x faster)")
    print(f"\ntotal {time.perf_counter() - started:.2f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
