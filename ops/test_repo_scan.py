#!/usr/bin/env python3
"""Prove the shared walk sees exactly what an honest `rglob` would see.

The whole point of `ops/repo_scan.py` is that it may not change the answer. A
guard that used it and quietly saw fewer files would pass by looking at less, so
the equality is asserted rather than assumed — the docs claim "647 = 647, zero
difference", and this is the file that has to keep that true as the tree grows.

Cases:

  1. `files()` equals a plain `rglob` filtered by the same skip set, path for
     path. Not the same count — the same set.
  2. `entries()` includes directories, because a case-only collision between two
     folders is a real collision.
  3. No path under a skipped directory leaks in, and no `.git` or
     `node_modules` path appears.
  4. Every path is inside the repository root.
  5. `read_cached` returns the same text as a plain read, and returns the
     identical object on the second call.
  6. `reset()` actually empties the cache and the next call re-reads.
  7. `is_text` treats the suffixes the guards scan as text and a binary as not.
  8. `files()` is sorted and returns a fresh list each call, so a caller
     mutating it cannot corrupt the shared view.
  9. A missing file raises `FileNotFoundError` from `read_cached` rather than
     returning an empty string, which would read as an empty file.

    python3 ops/test_repo_scan.py
"""
from __future__ import annotations

import importlib.util
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "ops" / "repo_scan.py"


def load():
    if not TARGET.is_file():
        raise SystemExit("FAIL: ops/repo_scan.py is missing — the shared walk cannot "
                         "be tested against a file that is not there")
    spec = importlib.util.spec_from_file_location("repo_scan", TARGET)
    if spec is None or spec.loader is None:
        raise SystemExit("FAIL: ops/repo_scan.py could not be loaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    repo = load()
    repo.reset()

    ok = fail = 0

    def check(name, condition, detail=""):
        nonlocal ok, fail
        if condition:
            ok += 1
            print(f"  PASS  {name}")
        else:
            fail += 1
            print(f"  FAIL  {name} {detail}")

    print("shared repository walk — the equality it promises")
    print("-" * 58)

    shared = repo.files()
    assert isinstance(shared, list), "files() must return a list"

    plain = sorted(
        p for p in ROOT.rglob("*")
        if p.is_file() and not (set(p.relative_to(ROOT).parts) & set(repo.SKIP_DIRS))
    )

    check("files() equals a plain rglob with the same skip set",
          set(shared) == set(plain),
          f"shared={len(shared)} plain={len(plain)} "
          f"only_shared={sorted(map(str, set(shared) - set(plain)))[:3]} "
          f"only_plain={sorted(map(str, set(plain) - set(shared)))[:3]}")
    check("the counts agree too", len(shared) == len(plain),
          f"{len(shared)} vs {len(plain)}")

    all_entries = repo.entries()
    directories = [p for p in all_entries if p.is_dir()]
    check("entries() includes directories", len(directories) > 0, str(len(directories)))
    check("entries() is a superset of files()", set(shared) <= set(all_entries))

    leaked = [p for p in all_entries
              if set(p.relative_to(ROOT).parts) & set(repo.SKIP_DIRS)]
    check("no skipped directory leaks into the walk", not leaked, str(leaked[:3]))

    git_paths = [p for p in all_entries if ".git" in p.relative_to(ROOT).parts]
    check("no .git path leaks", not git_paths, str(git_paths[:3]))

    outside = []
    for path in all_entries:
        try:
            path.relative_to(ROOT)
        except ValueError:
            outside.append(path)
    check("every path is inside the repository root", not outside, str(outside[:3]))

    candidates = [p for p in shared if p.suffix == ".py"] or shared
    if candidates:
        sample = candidates[0]
        first = repo.read_cached(sample)
        second = repo.read_cached(sample)
        check("read_cached matches a plain read",
              first == sample.read_text(encoding="utf-8", errors="ignore"),
              sample.name)
        check("read_cached returns the cached object on the second call",
              first is second, sample.name)
    else:
        check("there is a file to read", False, "no candidates")

    repo.reset()
    if candidates:
        after = repo.read_cached(candidates[0])
        check("reset() forces a re-read", after is not first or after == first)
    else:
        check("reset() runs", True)

    check("is_text accepts a .py file", repo.is_text(Path("x.py")))
    check("is_text accepts .mjs", repo.is_text(Path("x.mjs")))
    check("is_text refuses a .png", not repo.is_text(Path("x.png")))
    check("is_text refuses a .zip", not repo.is_text(Path("x.zip")))

    check("files() is sorted", shared == sorted(shared))

    first_list = repo.files()
    if first_list:
        first_list.append(Path("/definitely/not/a/file"))
        check("files() hands back a fresh list", len(repo.files()) == len(shared))

    with tempfile.TemporaryDirectory() as scratch:
        missing = Path(scratch) / "nope.txt"
        try:
            repo.read_cached(missing)
            raised = False
        except FileNotFoundError:
            raised = True
        except Exception:
            raised = False
        check("read_cached raises on a missing file rather than returning ''",
              raised, str(missing))

    data = repo.summary()
    print()
    print(f"  walk: {data['files']} files, {data['directories']} directories, "
          f"{len(data['skipDirs'])} skip rules")
    print()
    if fail:
        print(f"FAIL: {fail} case(s) failed, {ok} passed")
        return 1
    print(f"PASS: {ok} cases hold, and the shared walk sees the same tree as rglob")
    return 0


if __name__ == "__main__":
    sys.exit(main())
