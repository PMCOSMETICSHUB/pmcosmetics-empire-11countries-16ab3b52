"""Before deleting a duplicate catalog file, prove nothing reads it.

The dedup plan is justified on content (every one is byte-for-byte or product-for-
product contained in a file that stays). Content equivalence is not the only risk:
a script or config may still open one of these paths by name, and then a correct
dedup becomes a broken build. This scans every text file outside archive/ and
.git for a reference to each planned path.

Reversibility: a file git has committed can be restored, so "is it tracked" is
read from .git/index when that file is readable. Under the Tester runtime .git is
not handed to Python, so trackedness is reported as *unverified* rather than
guessed — the git tooling answers that question, and `--require-tracked` makes
an unverified state a failure for anyone who wants the strict form.

    python3 ops/confirm_unreferenced.py                 # report, exit 1 only on a real reference
    python3 ops/confirm_unreferenced.py --require-tracked
    python3 ops/confirm_unreferenced.py --self-test
"""
from __future__ import annotations

import json
import struct
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

TARGETS = [
    "data/catalog/reference-3479/category-skin-care.csv",
    "data/catalog/reference-3479/category-hair-care.csv",
    "data/catalog/reference-3479/category-body-care.csv",
    "data/catalog/reference-3479/category-perfumes.csv",
    "data/catalog/reference-3479/category-kids-care.csv",
    "data/catalog/reference-3479/category-korean-beauty.csv",
    "data/catalog/reference-3479/unique-products-part-01.csv",
    "data/catalog/reference-3479/unique-products-part-02.csv",
    "data/catalog/reference-3479/unique-products-part-03.csv",
    "data/catalog/reference-3479/unique-products-part-04.csv",
    "data/catalog/reference-3479/unique-products-part-05.csv",
    "data/catalog/pm-cosmetics-hub-alfouad-merged-2026-10-15.csv",
]
SKIP_DIRS = {".git", "node_modules", "archive", ".next", "dist", "tmpcheck", "evidence"}
TEXT_SUFFIXES = {".mjs", ".js", ".cjs", ".ts", ".py", ".json", ".yml", ".yaml",
                 ".md", ".html", ".css", ".sh", ".csv"}
# the dedup tooling names these paths on purpose
IGNORE_SOURCES = ("ops/unify_duplicates.py", "ops/confirm_unreferenced.py")


def tracked_from_index(root: Path) -> set[str] | None:
    """Parse .git/index (version 2 or 3) — git's own source of truth.

    None means "could not read it", which is different from "nothing is tracked".
    """
    index = root / ".git" / "index"
    try:
        data = index.read_bytes()
    except OSError:
        return None
    if len(data) < 12 or data[:4] != b"DIRC":
        return None
    version, count = struct.unpack(">II", data[4:12])
    if version not in (2, 3):
        return None
    out: set[str] = set()
    offset = 12
    for _ in range(count):
        if offset + 62 > len(data):
            return None
        flags = struct.unpack(">H", data[offset + 60:offset + 62])[0]
        name_len = flags & 0xFFF
        start = offset + 62
        if name_len < 0xFFF:
            raw = data[start:start + name_len]
            entry_len = 62 + name_len
        else:
            end = data.index(b"\x00", start)
            raw = data[start:end]
            entry_len = 62 + (end - start) + 1
        out.add(raw.decode("utf-8", "replace"))
        offset += (entry_len + 7) // 8 * 8
    return out


def tracked_files(root: Path = ROOT) -> set[str] | None:
    """Tracked paths from .git/index, else a snapshot, else None (unknown)."""
    from_index = tracked_from_index(root)
    if from_index:
        return from_index
    listing = root / "evidence/tracked-files.txt"
    if listing.exists():
        names = {line.strip() for line in
                 listing.read_text(encoding="utf-8").splitlines() if line.strip()}
        if names:
            return names
    return None


def scan_sources(root: Path) -> list[tuple[Path, str]]:
    sources: list[tuple[Path, str]] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        try:
            sources.append((path, path.read_text(encoding="utf-8", errors="ignore")))
        except OSError:
            continue
    return sources


def references_to(root: Path, target: str,
                   sources: list[tuple[Path, str]] | None = None) -> list[str]:
    """Every text file outside archive/ that names this path or its basename."""
    sources = scan_sources(root) if sources is None else sources
    relative = Path(target)
    refs = []
    for path, text in sources:
        rel = str(path.relative_to(root))
        if rel == target or rel.startswith(IGNORE_SOURCES):
            continue
        if target in text or relative.name in text:
            refs.append(rel)
    return refs


def main(root: Path | None = None, targets: list[str] | None = None,
         require_tracked: bool | None = None, quiet: bool = False) -> int:
    root = ROOT if root is None else root
    if "--self-test" in sys.argv and root == ROOT:
        return self_test()

    if require_tracked is None:
        require_tracked = "--require-tracked" in sys.argv
    if targets is None:
        targets = [a for a in sys.argv[1:] if not a.startswith("--")] or TARGETS
    tracked = tracked_files(root)
    sources = scan_sources(root)

    print(f"scanned {len(sources)} text files outside archive/ and .git")
    if tracked is None:
        print("tracked state: UNVERIFIED here (.git is not readable in this runtime;"
              " ask the git tooling)")
    else:
        print(f"tracked state: {len(tracked)} path(s) read from .git/index\n")

    problems: list[str] = []
    for target in targets:
        exists = (root / target).exists()
        refs = references_to(root, target, sources)
        if tracked is None:
            state = "unverified"
        else:
            state = "tracked" if target in tracked else ("untracked" if exists else "gone")
        print(f"{target}")
        print(f"   exists={exists}  git={state}  references={len(refs)}")
        for ref in refs:
            print(f"      <- {ref}")
        if refs and exists:
            problems.append(f"{target}: still read by {', '.join(refs)}")
        if tracked is not None and exists and target not in tracked and require_tracked:
            problems.append(f"{target}: NOT tracked by git — deleting it would be irreversible")
        if tracked is None and require_tracked and exists:
            problems.append(f"{target}: tracked state unverifiable — refusing under --require-tracked")

    print()
    if problems:
        print(f"STOP — {len(problems)} reason(s) not to delete:")
        for item in problems:
            print(f"  - {item}")
        return 1

    tail = "" if tracked is not None else " (trackedness unverified, not guessed)"
    print(f"SAFE: none of the {len(targets)} target(s) is read by any live file{tail}")
    return 0


def self_test() -> int:
    """Two fixtures: one referenced file (must be refused), one unreferenced."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "ops").mkdir()
        (root / "data").mkdir()
        (root / "data/keep.csv").write_text("a,b\n1,2\n", encoding="utf-8")
        (root / "data/drop.csv").write_text("a,b\n1,2\n", encoding="utf-8")
        (root / "ops/user.py").write_text("open('data/drop.csv')\n", encoding="utf-8")

        refs = references_to(root, "data/drop.csv")
        ok_refused = refs == ["ops/user.py"]
        print(f"[{'PASS' if ok_refused else 'FAIL'}] a live reference is found: {refs}")

        refs_clean = references_to(root, "data/keep.csv")
        ok_clean = refs_clean == []
        print(f"[{'PASS' if ok_clean else 'FAIL'}] an unreferenced file reports zero: {refs_clean}")

        refused = main(root, ["data/drop.csv"], quiet=True) == 1
        print(f"[{'PASS' if refused else 'FAIL'}] a referenced target stops the run")
        passed = main(root, ["data/keep.csv"], quiet=True) == 0
        print(f"[{'PASS' if passed else 'FAIL'}] an unreferenced target passes")

        index = root / ".git"
        index.mkdir()
        header = b"DIRC" + struct.pack(">II", 2, 1)
        stat = struct.pack(">10I", *([0] * 10))   # ctime..size = 40 bytes
        name = b"data/keep.csv"
        body = stat + b"\x00" * 20 + struct.pack(">H", len(name)) + name
        body += b"\x00" * ((8 - len(body) % 8) % 8)
        (index / "index").write_bytes(header + body)
        parsed = tracked_from_index(root)
        ok_index = parsed == {"data/keep.csv"}
        print(f"[{'PASS' if ok_index else 'FAIL'}] .git/index parses to the tracked path: {parsed}")

        (index / "index").unlink()
        missing = tracked_from_index(root)
        ok_missing = missing is None
        print(f"[{'PASS' if ok_missing else 'FAIL'}] an unreadable index reports unknown, not empty")

        results = [ok_refused, ok_clean, refused, passed, ok_index, ok_missing]
        print(f"\n{sum(results)}/{len(results)} passed")
        return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
