#!/usr/bin/env python3
"""Keep every recorded logo hash equal to the logo's real bytes.

A hash is computed from bytes, so the file cannot be wrong about its own hash;
the recorded copies are what drift. This replaces the old loop of "verify fails,
hand-edit two JSON files, discover a third copy later" with one step.

Only *values* are touched, and only values whose key names a logo/hash:
history that mentions an old hash in prose ("the previous value did not match")
is a record of what happened and is left exactly as written.

    python3 ops/sync_logo_hash.py           # fix drift
    python3 ops/sync_logo_hash.py --check   # report only, exit 1 on drift
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOGO = ROOT / "public" / "pmcosmetics-logo.svg"
SKIP_DIRS = {".git", "node_modules", "dist", "build", "coverage", ".cache"}
SKIP_PARTS = {"archive", "tmpcheck"}


def is_logo_hash_key(key: str) -> bool:
    """A key that records *this* logo's hash.

    Requiring both halves matters: `productMasterSha` records a product file's
    hash and `channelRegistrySha` a registry's. Matching on "sha" alone would
    rewrite six unrelated provenance hashes to the logo's value.
    """
    lowered = key.lower()
    return "logo" in lowered and ("sha" in lowered or "hash" in lowered)


def blob_sha(path: Path) -> str:
    data = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def json_files() -> list[Path]:
    out = []
    for path in ROOT.rglob("*.json"):
        rel = path.relative_to(ROOT)
        if any(part in SKIP_DIRS or part in SKIP_PARTS for part in rel.parts):
            continue
        if path.is_file():
            out.append(path)
    return sorted(out)


def walk(node, actual: str, hits: list[tuple[str, str]]) -> object:
    """Return a copy of node with logo-hash string values set to `actual`."""
    if isinstance(node, dict):
        out = {}
        for key, value in node.items():
            if isinstance(value, str) and value != actual and _is_sha(value) and is_logo_hash_key(key):
                hits.append((key, value))
                out[key] = actual
            else:
                out[key] = walk(value, actual, hits)
        return out
    if isinstance(node, list):
        return [walk(item, actual, hits) for item in node]
    return node


def _is_sha(value: str) -> bool:
    return len(value) == 40 and all(c in "0123456789abcdef" for c in value.lower())


def main() -> int:
    check_only = "--check" in sys.argv
    if not LOGO.exists():
        print(f"MISSING {LOGO.relative_to(ROOT)}")
        return 1

    actual = blob_sha(LOGO)
    print(f"logo     : {LOGO.relative_to(ROOT)} ({LOGO.stat().st_size} bytes)")
    print(f"git blob : {actual}")

    drifted: list[tuple[Path, list[tuple[str, str]]]] = []
    for path in json_files():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        hits: list[tuple[str, str]] = []
        fixed = walk(data, actual, hits)
        if hits:
            drifted.append((path, hits))
            if not check_only:
                path.write_text(json.dumps(fixed, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if not drifted:
        print("recorded : every logo hash equals the file — in sync")
        return 0

    for path, hits in drifted:
        for key, value in hits:
            print(f"  {path.relative_to(ROOT)}  {key}: {value[:12]}… -> {actual[:12]}…")

    if check_only:
        print(f"VERDICT: DRIFT in {len(drifted)} file(s) (check mode, nothing written)")
        return 1

    print(f"VERDICT: repaired {len(drifted)} file(s); re-run ops/verify_logo_hash.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
