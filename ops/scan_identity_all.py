#!/usr/bin/env python3
"""Inventory every phone number and email in the repository, then classify it.

Read-only: prints a report of what is NOT the master number or the canonical
email (shukrypeter79@gmail.com). Both are read from
config/brand-identity.json — the file that owns them — instead of being
restated here, so changing the master does not leave this report measuring the
previous one.

    python3 ops/scan_identity_all.py            # human report
    python3 ops/scan_identity_all.py --json     # machine readable

Exemptions (documented, never edited by this script):
  * config/account-review-2026-10-14.md  — the audit that *records* old accounts
  * node_modules/, .git/, dist/, build/
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _identity() -> tuple[str, str, str]:
    """(master local, master international, primary email) from config."""
    brand = json.loads((ROOT / "config/brand-identity.json").read_text(encoding="utf-8"))
    master = brand["masterController"]
    return master["number"], master["international"], brand["policy"]["primaryEmail"]


MASTER_LOCAL, MASTER_INTL, MASTER_EMAIL = _identity()

PHONE = re.compile(r"(?<!\d)(?:\+?20)?0?1[0125]\d{8}(?!\d)")
EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")

SKIP_DIRS = {".git", "node_modules", "dist", "build", ".cache", "coverage", "tmpcheck"}
SKIP_SUFFIX = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".woff", ".woff2",
               ".ttf", ".otf", ".dmg", ".zip", ".pdf", ".mp4", ".sqlite", ".db"}
EXEMPT = {"config/account-review-2026-10-14.md"}

# Placeholder / non-routable addresses that are not identities at all.
EMAIL_ALLOW = {
    "your_email@gmail.com",
    "example@example.com",
}


def normalise(raw: str) -> str:
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("20") and len(digits) == 12:
        digits = "0" + digits[2:]
    if digits.startswith("1") and len(digits) == 11:
        digits = "0" + digits
    return digits


def main() -> int:
    bad_phones: dict[str, list[str]] = defaultdict(list)
    good_phones = 0
    bad_emails: dict[str, list[str]] = defaultdict(list)
    good_emails = 0
    scanned = 0

    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if path.suffix.lower() in SKIP_SUFFIX:
            continue
        if str(rel).replace("\\", "/") in EXEMPT:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        scanned += 1

        for match in PHONE.findall(text):
            if normalise(match) in {MASTER_LOCAL, MASTER_INTL}:
                good_phones += 1
            else:
                bad_phones[match].append(str(rel))

        for match in EMAIL.findall(text):
            lowered = match.lower().strip(".,;:)('\"")
            if lowered in EMAIL_ALLOW:
                continue
            if lowered == MASTER_EMAIL:
                good_emails += 1
            else:
                bad_emails[lowered].append(str(rel))

    report = {
        "filesScanned": scanned,
        "masterPhone": MASTER_LOCAL,
        "masterEmail": MASTER_EMAIL,
        "masterPhoneOccurrences": good_phones,
        "masterEmailOccurrences": good_emails,
        "offMasterPhones": {k: sorted(set(v)) for k, v in sorted(bad_phones.items())},
        "offMasterEmails": {k: sorted(set(v)) for k, v in sorted(bad_emails.items())},
    }

    if "--json" in sys.argv:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0

    print("PM COSMETICS HUB — identity scan (read-only)")
    print("-" * 58)
    print(f"files scanned            {scanned}")
    print(f"master email occurrences {good_emails}   ({MASTER_EMAIL})")
    print(f"master phone occurrences {good_phones}   ({MASTER_LOCAL} / {MASTER_INTL})")
    print(f"off-master phones        {len(bad_phones)}")
    print(f"off-master emails        {len(bad_emails)}")
    if bad_phones:
        print("\nPHONES NOT ON THE MASTER NUMBER")
        for number, files in sorted(bad_phones.items()):
            print(f"  {number}")
            for f in sorted(set(files))[:6]:
                print(f"      {f}")
            if len(set(files)) > 6:
                print(f"      … {len(set(files)) - 6} more files")
    if bad_emails:
        print("\nEMAILS NOT THE MASTER EMAIL")
        for email, files in sorted(bad_emails.items()):
            print(f"  {email}")
            for f in sorted(set(files))[:6]:
                print(f"      {f}")
            if len(set(files)) > 6:
                print(f"      … {len(set(files)) - 6} more files")
    print("\n(no files were modified)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
