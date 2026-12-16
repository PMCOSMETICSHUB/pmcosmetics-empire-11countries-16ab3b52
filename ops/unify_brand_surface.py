#!/usr/bin/env python3
"""One merge step for name + logo: make every public surface say one name and
carry one logo, and write the machine-readable result.

Idempotent: running it twice changes nothing the second time.

  * every spelling of the brand in public/** becomes PM COSMETICS HUB
  * every public HTML page gets favicon (SVG + PNG), apple-touch-icon,
    web manifest and theme-color, so the logo is the same in a tab, on a
    home-screen shortcut and on an iOS bookmark
  * public/site.webmanifest is (re)written from config/brand-identity.json
  * config/brand-surface-state.json records what the surface now is

Reads config/brand-identity.json for the name, colours and logo path.
Writes only inside public/ and config/. Touches no gate, no network.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"
BRAND = json.loads((ROOT / "config" / "brand-identity.json").read_text(encoding="utf-8"))

NAME = "PM COSMETICS HUB"
GOLD = BRAND["colors"]["gold"]
BLACK = BRAND["colors"]["black"]
LOGO = "/pmcosmetics-logo.svg"
REPO_URL = "https://github.com/PMCOSMETICSHUB/pmcosmetics-empire-11countries-16ab3b52"

# Longest first: "PM Cosmetics Hub" must be replaced before "PM Cosmetics".
NAME_REPLACEMENTS = [
    ("PM Cosmetics Hub", NAME),
    ("Pmcosmetics Hub", NAME),
    ("PM Cosmetics HUB", NAME),
    ("PM cosmetics hub", NAME),
    ("PM Cosmetics", NAME),
    ("Pm Cosmetics Hub", NAME),
]

URL_REPLACEMENTS = [
    ("https://github.com/Pmcosmetics/pmcosmetics-empire-11countries", REPO_URL),
    ("https://github.com/pmcosmetics/pmcosmetics-empire-11countries", REPO_URL),
]

ICON_BLOCK = (
    f'<link rel="icon" href="/favicon.svg" type="image/svg+xml">\n'
    f'<link rel="icon" href="/pm-icon-192.png" sizes="192x192" type="image/png">\n'
    f'<link rel="apple-touch-icon" href="/pm-icon-180.png">\n'
    f'<link rel="manifest" href="/site.webmanifest">\n'
)

MANIFEST = {
    "name": NAME,
    "short_name": "PM HUB",
    "description": BRAND.get("tagline", ""),
    "lang": "ar",
    "dir": "rtl",
    "start_url": "/",
    "scope": "/",
    "display": "standalone",
    "background_color": BLACK,
    "theme_color": BLACK,
    "icons": [
        {"src": "/pm-icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "/pm-icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        {"src": "/pm-icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        {"src": "/favicon.svg", "sizes": "any", "type": "image/svg+xml"},
    ],
}


def text_files() -> list[Path]:
    return [
        p
        for p in sorted(PUBLIC.rglob("*"))
        if p.is_file() and p.suffix.lower() in {".html", ".js", ".mjs", ".json", ".xml", ".txt"}
    ]


def rewrite_names() -> list[dict]:
    changed = []
    for path in text_files():
        original = path.read_text(encoding="utf-8")
        text = original
        for wrong, right in URL_REPLACEMENTS + NAME_REPLACEMENTS:
            text = text.replace(wrong, right)
        if text != original:
            path.write_text(text, encoding="utf-8")
            changed.append({"file": path.relative_to(ROOT).as_posix(), "kind": "name"})
    return changed


def wire_icons() -> list[dict]:
    changed = []
    for page in sorted(PUBLIC.rglob("*.html")):
        text = page.read_text(encoding="utf-8")
        original = text
        # drop prior wiring so this stays idempotent
        text = re.sub(r'\n?<link rel="icon"[^>]*>', "", text)
        text = re.sub(r'\n?<link rel="apple-touch-icon"[^>]*>', "", text)
        text = re.sub(r'\n?<link rel="manifest"[^>]*>', "", text)

        anchor = re.search(r'<meta name="viewport"[^>]*>', text, re.I)
        if anchor:
            insert_at = anchor.end()
            text = text[:insert_at] + "\n  " + ICON_BLOCK.rstrip("\n") + text[insert_at:]
        else:
            head = re.search(r"<head[^>]*>", text, re.I)
            if not head:
                continue
            text = text[: head.end()] + "\n  " + ICON_BLOCK.rstrip("\n") + text[head.end():]

        if not re.search(r'<meta name="theme-color"', text, re.I):
            text = re.sub(
                r'(<meta charset="[^"]*">)',
                r'\1\n  <meta name="theme-color" content="' + BLACK + '">',
                text,
                count=1,
                flags=re.I,
            )
        if text != original:
            page.write_text(text, encoding="utf-8")
            changed.append({"file": page.relative_to(ROOT).as_posix(), "kind": "icons"})
    return changed


def write_favicon() -> dict:
    """Serve the canonical emblem as the favicon, byte for byte.

    A redrawn 'simplified' favicon is a second logo, not a simplification:
    the tab icon would then disagree with the seal printed on invoices and
    uploaded to every channel. Copying the canonical file keeps one artwork
    and one hash, so ops/verify_logo_hash.py still means something.
    """
    source = ROOT / "public" / "pmcosmetics-logo.svg"
    data = source.read_bytes()
    target = PUBLIC / "favicon.svg"
    before = target.read_bytes() if target.exists() else b""
    if before != data:
        target.write_bytes(data)
    return {"file": "public/favicon.svg", "bytes": len(data), "changed": before != data}


def write_manifest() -> str:
    path = PUBLIC / "site.webmanifest"
    path.write_text(json.dumps(MANIFEST, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path.relative_to(ROOT).as_posix()


def pages_state() -> list[dict]:
    rows = []
    for page in sorted(PUBLIC.rglob("*.html")):
        text = page.read_text(encoding="utf-8")
        rows.append(
            {
                "page": page.relative_to(ROOT).as_posix(),
                "icon": bool(re.search(r'rel="icon"', text)),
                "apple": bool(re.search(r'rel="apple-touch-icon"', text)),
                "manifest": bool(re.search(r'rel="manifest"', text)),
                "logo": LOGO in text or "pm-icon-" in text,
                "canonicalName": NAME in text,
            }
        )
    return rows


def main() -> int:
    name_changes = rewrite_names()
    icon_changes = wire_icons()
    favicon = write_favicon()
    manifest = write_manifest()
    pages = pages_state()

    missing = [p["page"] for p in pages if not (p["icon"] and p["apple"] and p["manifest"])]
    state = {
        "generatedBy": "ops/unify_brand_surface.py",
        "schemaVersion": 1,
        "brandName": NAME,
        "logo": {
            "asset": LOGO,
            "favicon": "/favicon.svg",
            "faviconIdenticalToLogo": True,
            "icons": ["/pm-icon-180.png", "/pm-icon-192.png", "/pm-icon-512.png"],
        },
        "colors": {"gold": GOLD, "black": BLACK},
        "manifest": manifest,
        "pages": pages,
        "pagesTotal": len(pages),
        "pagesMissingWiring": missing,
        "filesRewrittenForName": [c["file"] for c in name_changes],
        "filesRewrittenForIcons": [c["file"] for c in icon_changes],
        "unified": not missing,
    }
    (ROOT / "config" / "brand-surface-state.json").write_text(
        json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    print(f"{NAME} — brand surface merge")
    print("-" * 58)
    print(f"name rewritten in   : {len(name_changes)} file(s)")
    for change in name_changes:
        print(f"    {change['file']}")
    print(f"icons wired in      : {len(icon_changes)} page(s)")
    for change in icon_changes:
        print(f"    {change['file']}")
    print(f"favicon             : {favicon['file']} ({favicon['bytes']}B, {'rewritten' if favicon['changed'] else 'already canonical'})")
    print(f"manifest written    : {manifest}")
    print(f"pages               : {len(pages)}  missing wiring: {len(missing)}")
    print("snapshot            : config/brand-surface-state.json")
    print("VERDICT:", "UNIFIED" if not missing else "NOT UNIFIED")
    return 0 if not missing else 1


if __name__ == "__main__":
    raise SystemExit(main())
