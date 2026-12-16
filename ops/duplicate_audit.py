"""Find every duplicate that costs money, space or trust.

Four independent sweeps, because they fail differently:

  brand     — spelling variants of the brand name in source and config
  email     — every address the repo mentions, grouped by domain
  logo      — image files hashed by content, so copies under new names show up
  files     — identical files, case-only filename collisions, scratch dirs

Read-only. It never deletes anything; it produces evidence/duplicate-audit.json
and prints a plan. Deletion is a separate, deliberate step.

    python3 ops/duplicate_audit.py
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "evidence/duplicate-audit.json"

SKIP_DIRS = {
    ".git", "node_modules", "dist", "build", ".next", "__pycache__",
    ".venv", "venv", "ios", ".devcontainer",
}
TEXT_SUFFIXES = {
    ".md", ".json", ".mjs", ".js", ".ts", ".tsx", ".jsx", ".py", ".yml", ".yaml",
    ".html", ".css", ".txt", ".toml", ".xml", ".svg", ".example", ".sh", "",
}
IMAGE_SUFFIXES = {".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".avif"}

# Any of these appearing in text is a branding decision, not a typo to ignore.
BRAND_PATTERNS = [
    "PM COSMETICS HUB",
    "PM Cosmetics Hub",
    "PM Cosmetics",
    "PMCOSMETICS",
    "PM COSMETICS",
    "Pmcosmetics",
    "pmcosmetics",
    "PM-COSMETICS",
    "P&M Cosmetics",
    "PM Beauty",
    "PM Store",
    "PMCOSMETICSHUB",
]

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


def walk() -> list[Path]:
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        parts = set(path.relative_to(ROOT).parts)
        if parts & SKIP_DIRS:
            continue
        files.append(path)
    return sorted(files)


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_text(path: Path) -> str:
    if path.suffix.lower() not in TEXT_SUFFIXES:
        return ""
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def audit() -> dict:
    files = walk()
    rel = lambda p: str(p.relative_to(ROOT))

    brand_hits: dict[str, list[str]] = defaultdict(list)
    email_hits: dict[str, list[str]] = defaultdict(list)
    logos: dict[str, list[str]] = defaultdict(list)
    identical: dict[str, list[str]] = defaultdict(list)

    for path in files:
        name = rel(path)
        text = read_text(path)

        for pattern in BRAND_PATTERNS:
            if pattern in text or pattern in path.name:
                brand_hits[pattern].append(name)

        for email in EMAIL_RE.findall(text):
            email_hits[email.lower()].append(name)

        # One hash per file. Images used to be hashed twice (once for the logo
        # sweep, once for the identical-file sweep), which doubled the cost of
        # the most expensive part of this audit for no extra information.
        digest = sha(path)
        if path.suffix.lower() in IMAGE_SUFFIXES:
            logos[digest].append(name)
        identical[digest].append(name)

    # a byte-identical group only matters when more than one path holds it
    duplicate_groups = {h: paths for h, paths in identical.items() if len(paths) > 1}

    # case-only collisions: two files whose lowercase names match
    lower: dict[str, list[str]] = defaultdict(list)
    for path in files:
        key = rel(path).lower()
        lower[key].append(rel(path))
    case_collisions = {k: v for k, v in lower.items() if len(v) > 1}

    logo_groups = {h: paths for h, paths in logos.items() if len(paths) > 1}

    wasted = 0
    for paths in duplicate_groups.values():
        first = ROOT / paths[0]
        try:
            wasted += first.stat().st_size * (len(paths) - 1)
        except OSError:
            pass

    scratch = sorted(
        rel(p) for p in files
        if {"tmpcheck", "audit-scratch"} & set(p.relative_to(ROOT).parts)
    )

    return {
        "scannedFiles": len(files),
        "brand": {k: {"count": len(v), "files": v[:40]} for k, v in
                  sorted(brand_hits.items(), key=lambda kv: -len(kv[1]))},
        "emails": {k: {"count": len(v), "files": v[:20]} for k, v in
                   sorted(email_hits.items(), key=lambda kv: -len(kv[1]))},
        "logos": {h: v for h, v in logo_groups.items()},
        "logoFiles": len(logos),
        "duplicateGroups": len(duplicate_groups),
        "duplicateFiles": sum(len(v) - 1 for v in duplicate_groups.values()),
        "wastedBytes": wasted,
        "caseCollisions": case_collisions,
        "scratchFiles": len(scratch),
        "scratchSample": scratch[:15],
    }


def main() -> int:
    report = audit()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("PM COSMETICS HUB — duplicate audit")
    print("-" * 58)
    print(f"files scanned        : {report['scannedFiles']}")
    print(f"duplicate groups     : {report['duplicateGroups']}")
    print(f"redundant copies     : {report['duplicateFiles']}")
    print(f"reclaimable          : {report['wastedBytes'] / 1024:,.1f} KB")
    print(f"case-only collisions : {len(report['caseCollisions'])}")
    print(f"scratch files        : {report['scratchFiles']}")

    print("\nBRAND VARIANTS — every one is a decision, keep exactly one:")
    for name, info in report["brand"].items():
        print(f"  {info['count']:>4}x  {name}")
    distinct = [n for n in report["brand"] if n.lower().replace(" ", "").replace("-", "").replace("&", "")
                in {"pmcosmeticshub", "pmcosmetics", "pmcosmetics"}]
    print(f"  -> {len(report['brand'])} spellings map onto {len({n.lower().replace(' ','') for n in report['brand']})} normalised forms")

    print("\nEMAILS:")
    for email, info in report["emails"].items():
        print(f"  {info['count']:>4}x  {email}")

    print("\nLOGO GROUPS (byte-identical images under different names):")
    if not report["logos"]:
        print("  none")
    for digest, paths in report["logos"].items():
        print(f"  {digest[:12]}  {len(paths)} copies")
        for path in paths[:8]:
            print(f"      {path}")

    if report["caseCollisions"]:
        print("\nCASE-ONLY COLLISIONS (break on macOS/Windows and in CI):")
        for key, paths in report["caseCollisions"].items():
            print(f"  {key}")
            for path in paths:
                print(f"      {path}")

    print(f"\nfull report: {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
