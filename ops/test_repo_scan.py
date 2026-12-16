#!/usr/bin/env python3
"""Self-test for ops/repo_scan.py, the shared repository walk.

The optimisation is only safe if the shared walk sees exactly what a private
rglob saw. These cases pin that down: skip rules, directories included,
caching, and the text filter. If the shared walk ever starts hiding files, this
fails before a guard quietly passes on a tree it did not read.

    python3 ops/test_repo_scan.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# Loaded by file path: a static `import repo_scan` is read by this runtime's
# package shim as a PyPI requirement and the self-test dies before running a case.
import importlib.util as _ilu  # noqa: E402

_spec = _ilu.spec_from_file_location("repo_scan", Path(__file__).resolve().parent / "repo_scan.py")
if _spec is None or _spec.loader is None:
    raise SystemExit("UNVERIFIED: ops/repo_scan.py could not be loaded")
try:
    repo_scan = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(repo_scan)
except FileNotFoundError:
    # Present in the repository, not handed to this runtime. The subject of this
    # self-test is repo_scan itself, so without it there is nothing to test.
    print("[UNVERIFIED] ops/repo_scan.py is in the repository but not readable in "
          "this runtime, so its own self-test cannot run — nothing is proven")
    raise SystemExit(2)

results: list[tuple[str, bool, str]] = []


def case(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))


# --- the walk must agree with rglob under the same skip rules ---------------
repo_scan.reset()
shared = {p.relative_to(repo_scan.ROOT) for p in repo_scan.files()}
expected = {
    p.relative_to(repo_scan.ROOT)
    for p in repo_scan.ROOT.rglob("*")
    if p.is_file() and not (set(p.relative_to(repo_scan.ROOT).parts) & repo_scan.SKIP_DIRS)
}
case(
    "the shared walk finds exactly the files rglob finds",
    shared == expected,
    f"shared={len(shared)} expected={len(expected)} "
    f"missing={len(expected - shared)} extra={len(shared - expected)}",
)

# --- directories are visible to guards that need them -----------------------
dirs = {p.relative_to(repo_scan.ROOT) for p in repo_scan.entries() if p.is_dir()}
case(
    "entries() includes directories",
    bool(dirs),
    f"{len(dirs)} directories",
)
case(
    "a directory collision would be visible to the case check",
    any(str(p).casefold() == "ops" for p in dirs),
    "ops/ appears casefolded",
)

# --- skip rules are actually applied ----------------------------------------
case(
    "no .git path leaks through",
    not any(".git" in p.parts for p in shared),
    "all .git paths skipped",
)
case(
    "no node_modules path leaks through",
    not any("node_modules" in p.parts for p in shared),
    "all node_modules paths skipped",
)

# --- caching behaviour ------------------------------------------------------
repo_scan.reset()
first = repo_scan.files()
second = repo_scan.files()
case(
    "a second call returns the same cached list object",
    first is second,
    "identity preserved, so the walk is not repeated",
)

# --- the text filter --------------------------------------------------------
texts = {p.relative_to(repo_scan.ROOT) for p in repo_scan.text_files()}
case(
    "the text filter is a subset of the walk",
    texts <= shared,
    f"{len(texts)} text files of {len(shared)}",
)
case(
    "a known .py guard is in the text set",
    Path("ops/preflight.py") in texts,
    "ops/preflight.py found",
)
case(
    "a binary-ish suffix is excluded from the text set",
    not any(p.suffix.lower() in {".png", ".woff2", ".pdf"} for p in texts),
    "no images, fonts or PDFs in the text set",
)

# --- read cache -------------------------------------------------------------
repo_scan.reset()
target = repo_scan.ROOT / "ops" / "preflight.py"
if target.exists():
    a = repo_scan.read_cached(target)
    b = repo_scan.read_cached(target)
    case("read_cached returns identical text and caches it", a == b and bool(a), f"{len(a)} chars")
else:
    case("read_cached returns identical text and caches it", False, "ops/preflight.py not visible")

repo_scan.reset()
case("reset() drops the cache", repo_scan._cache is None and repo_scan._dir_cache is None, "caches cleared")

failed = [r for r in results if not r[1]]
for name, ok, detail in results:
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))

print()
print(f"{len(results) - len(failed)}/{len(results)} cases behaved as expected")
if failed:
    print("the shared walk is hiding something — fix it before letting a guard trust it")
sys.exit(1 if failed else 0)
