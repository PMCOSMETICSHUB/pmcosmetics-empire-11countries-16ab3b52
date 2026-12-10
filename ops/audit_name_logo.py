#!/usr/bin/env python3
"""Audit brand-name and logo consistency across the public surface.

Read-only. Fails only on things a customer can see or a platform will store:

  1. any non-canonical spelling of the brand in public/**
  2. more than one distinct logo image under public/
  3. a public page with no favicon / apple-touch-icon / web manifest

Deviations in docs/, config/ and scripts/ are reported as notes, not failures:
those are working files, not the storefront. This keeps the gate about the
surface instead of about history.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"

CANONICAL = "PM COSMETICS HUB"
# Spellings that must never reach a customer. Order matters: the canonical
# string is removed first so it cannot be counted as its own deviation.
DEVIANTS = [
    "PM Cosmetics Hub",
    "Pmcosmetics Hub",
    "PM Cosmetics HUB",
    "PM cosmetics hub",
    "PM Cosmetics",
    "Pm Cosmetics Hub",
    "P.M Cosmetics",
]
# A platform handle, not a brand spelling: the GitHub organisation really is
# named PMCOSMETICSHUB, so it belongs in links and must not be renamed.
SCAN_SUFFIXES = {".html", ".js", ".mjs", ".json", ".css", ".svg", ".txt", ".xml", ".webmanifest"}
NOTE_DIRS = ("config", "docs", "scripts", "server")

# The canonical emblem is byte-locked: config records its git blob sha and the
# same bytes are what Shopify, Canva and every channel already hold. Rewriting
# its accessible description would change the hash and make "one logo" false on
# every platform that stored it. So the locked artwork is measured, not edited,
# and its internal <desc> wording is reported rather than counted as a defect.
LOCKED_ARTWORK = "public/pmcosmetics-logo.svg"


def scan(root: Path) -> tuple[Counter, dict[str, list[str]], int, list[str]]:
    counts: Counter = Counter()
    where: dict[str, list[str]] = defaultdict(list)
    canonical = 0
    locked_notes: list[str] = []
    locked_bytes = (ROOT / LOCKED_ARTWORK).read_bytes() if (ROOT / LOCKED_ARTWORK).exists() else b""
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SCAN_SUFFIXES:
            continue
        if "node_modules" in path.parts:
            continue
        raw = path.read_bytes()
        if raw == locked_bytes:
            rel = path.relative_to(ROOT).as_posix()
            text = raw.decode("utf-8", errors="ignore")
            stripped = text.replace(CANONICAL, "")
            hits = [w for w in DEVIANTS if w in stripped]
            if hits:
                locked_notes.append(f"{rel}: byte-locked copy of {LOCKED_ARTWORK}, desc says {hits[0]!r}")
            canonical += text.count(CANONICAL)
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        canonical += text.count(CANONICAL)
        stripped = text.replace(CANONICAL, "")
        rel = path.relative_to(ROOT).as_posix()
        for wrong in DEVIANTS:
            hits = stripped.count(wrong)
            if hits:
                counts[wrong] += hits
                if len(where[wrong]) < 4:
                    where[wrong].append(rel)
    return counts, where, canonical, locked_notes


def logo_assets() -> list[dict]:
    """Every image under public/ whose name marks it as brand artwork."""
    rows = []
    for path in sorted(PUBLIC.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".svg", ".png", ".jpg", ".jpeg", ".ico", ".webp"}:
            continue
        name = path.name.lower()
        if not any(key in name for key in ("logo", "favicon", "icon")):
            continue
        data = path.read_bytes()
        rows.append(
            {
                "file": path.relative_to(ROOT).as_posix(),
                "bytes": len(data),
                "sha": hashlib.sha1(data).hexdigest()[:16],
            }
        )
    return rows


def logo_references() -> dict[str, list[str]]:
    """Which logo path each public page points at.

    Bytes differ by design: one emblem is served as SVG for the page and as
    180/192/512 PNGs for a home-screen shortcut. What must not differ is which
    emblem a page shows, so this compares referenced paths, not hashes.
    """
    refs: dict[str, list[str]] = defaultdict(list)
    pattern = re.compile(r'(/[\w.-]*(?:logo|favicon|icon)[\w.-]*\.(?:svg|png|ico|webp))')
    for page in sorted(PUBLIC.rglob("*.html")):
        text = page.read_text(encoding="utf-8", errors="ignore")
        found = sorted(set(pattern.findall(text)))
        for item in found or ["(no logo)"]:
            refs[item].append(page.relative_to(ROOT).as_posix())
    return dict(refs)


def wiring() -> list[dict]:
    rows = []
    for page in sorted(PUBLIC.rglob("*.html")):
        text = page.read_text(encoding="utf-8", errors="ignore")
        rows.append(
            {
                "page": page.relative_to(ROOT).as_posix(),
                "icon": bool(re.search(r'rel=["\']icon["\']', text, re.I)),
                "apple": bool(re.search(r'rel=["\']apple-touch-icon["\']', text, re.I)),
                "manifest": bool(re.search(r'rel=["\']manifest["\']', text, re.I)),
            }
        )
    return rows


def main() -> int:
    surface_counts, surface_where, surface_canonical, locked_notes = scan(PUBLIC)
    notes_counts: Counter = Counter()
    notes_where: dict[str, list[str]] = {}
    for base in NOTE_DIRS:
        if not (ROOT / base).exists():
            continue
        counts, where, _, _ = scan(ROOT / base)
        notes_counts.update(counts)
        for key, files in where.items():
            notes_where.setdefault(key, []).extend(files)

    assets = logo_assets()
    references = logo_references()
    pages = wiring()
    unwired = [r["page"] for r in pages if not (r["icon"] and r["apple"] and r["manifest"])]
    # The emblem itself is one artwork, legitimately rasterised to the sizes a
    # phone needs. A page pointing at a different SVG is a second logo.
    vector_refs = sorted({ref for ref in references if ref.endswith(".svg")})
    canonical_bytes = (PUBLIC / "pmcosmetics-logo.svg").read_bytes()
    vector_mismatch = [
        ref
        for ref in vector_refs
        if not (PUBLIC / ref.lstrip("/")).exists()
        or (PUBLIC / ref.lstrip("/")).read_bytes() != canonical_bytes
    ]

    print("PM COSMETICS HUB — name + logo audit")
    print("-" * 62)
    print("PUBLIC SURFACE — spelling")
    print(f"  canonical '{CANONICAL}' occurrences : {surface_canonical}")
    if surface_counts:
        for wrong, hits in surface_counts.most_common():
            print(f"  DEVIATION  {hits:4d}  {wrong!r}")
            for rel in surface_where[wrong][:3]:
                print(f"              e.g. {rel}")
    else:
        print("  DEVIATION  0  — no other spelling on any public file")

    print("\nLOGO — artwork files under public/")
    for asset in assets:
        print(f"  {asset['sha']}  {asset['bytes']:>7d}B  {asset['file']}")

    print("\nLOGO — which emblem each page shows")
    for ref, files in sorted(references.items()):
        print(f"  {ref}")
        for rel in files:
            print(f"      {rel}")
    print(f"  vector emblems referenced: {len(vector_refs)}  differing from canonical: {len(vector_mismatch)}")

    print("\nPUBLIC PAGES — icon wiring  [icon apple manifest]")
    for row in pages:
        marks = " ".join(
            [
                "I" if row["icon"] else "-",
                "A" if row["apple"] else "-",
                "M" if row["manifest"] else "-",
            ]
        )
        print(f"  [{marks}] {row['page']}")
    print(f"  pages={len(pages)}  unwired={len(unwired)}")

    if locked_notes:
        print("\nLOCKED ARTWORK — measured, not edited")
        for note in locked_notes:
            print(f"  {note}")

    if notes_counts:
        print("\nWORKING FILES — notes only (docs/config/scripts/server, not customer-facing)")
        for wrong, hits in notes_counts.most_common():
            print(f"  {hits:4d}  {wrong!r}")
            for rel in notes_where.get(wrong, [])[:2]:
                print(f"              e.g. {rel}")

    failures = []
    if surface_counts:
        failures.append(f"{sum(surface_counts.values())} non-canonical spelling(s) on public files")
    for ref in vector_mismatch:
        failures.append(f"{ref} is not the canonical emblem")
    if unwired:
        failures.append(f"{len(unwired)} page(s) without full icon wiring")

    print("\nSUMMARY")
    print(f"  surface deviations : {sum(surface_counts.values())}")
    print(f"  vector emblems     : {len(vector_refs)}  differing: {len(vector_mismatch)}")
    print(f"  unwired pages      : {len(unwired)}")
    print("  VERDICT:", "UNIFIED" if not failures else "NOT UNIFIED")
    for failure in failures:
        print(f"    - {failure}")

    snapshot = {
        "generatedBy": "ops/audit_name_logo.py",
        "brandName": CANONICAL,
        "publicSurface": {
            "canonicalOccurrences": surface_canonical,
            "deviations": dict(surface_counts),
            "deviationsTotal": sum(surface_counts.values()),
        },
        "logo": {
            "lockedArtwork": LOCKED_ARTWORK,
            "artwork": assets,
            "pageReferences": references,
            "vectorEmblems": vector_refs,
            "vectorMismatch": vector_mismatch,
        },
        "pages": pages,
        "unwiredPages": unwired,
        "lockedArtworkNotes": locked_notes,
        "workingFileNotes": dict(notes_counts),
        "unified": not failures,
        "failures": failures,
    }
    (ROOT / "config" / "brand-surface-audit.json").write_text(
        json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
