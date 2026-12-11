#!/usr/bin/env python3
"""Single-number audit for config/.

Fails if any routing field (phone, WhatsApp, catalog link) holds a number that is
not in policy.approvedNumbers. Only the explicit retired / alias / legacy keys in
config/brand-identity.json may still carry an old number, because they exist to
document the retirement.

The approved set is never restated here: an audit that hardcodes the number it is
auditing certifies its own copy, and fails the day the owner changes the number
correctly. It is read from config/brand-identity.json.

Usage: python scripts/audit_config_numbers.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
PHONE = re.compile(r"(?<!\d)(?:\+?20|0)?1[0125]\d{8}(?!\d)")


# The approved set belongs to config/brand-identity.json. Reading it there keeps
# this audit and the policy from becoming two lists that disagree.
def _approved_set() -> set[str]:
    brand = json.loads((ROOT / "config/brand-identity.json").read_text(encoding="utf-8"))
    out: set[str] = set()
    for number in brand["policy"]["approvedNumbers"]:
        digits = re.sub(r"\D", "", number)
        out.add(digits)
        if digits.startswith("0"):
            out.add("20" + digits[1:])          # 201...
            out.add("+20" + digits[1:])         # +201...
            out.add(digits[1:])                 # 1203...
    return out


def _master_local() -> str:
    brand = json.loads((ROOT / "config/brand-identity.json").read_text(encoding="utf-8"))
    return brand["masterController"]["number"]


APPROVED = _approved_set()

# Keys allowed to mention a retired number (documentation of the retirement).
ALLOWED_KEYS = {"numberAliases", "retiredNumbers", "_comment"}
ALLOWED_FILES = {"account-review-2026-10-14.md"}

# `config/tracked-files.txt` is a list of PATH NAMES, not a routing table. It
# named `archive/legacy-Pm/feeds/itunes/1528993866.csv`, an inherited iTunes feed
# id, and the phone regex read that as a phone number: the single-number audit
# failed on a filename and could not tell a path from a route. That is the same
# defect shape as every other one in this repository — a fact stated about the
# wrong subject — so the file is exempt BY NAME and the exemption is written down
# here rather than the identifier being renamed out of the way.
PATH_LISTS = {"tracked-files.txt"}

# Declares other people's numbers, each with the basis it rests on, so
# ops/check_merchant_pii.py can name them THIRD-PARTY rather than silently
# clearing them. It is not a routing table: this audit asks whether a ROUTE is
# unapproved, and the guard that reads the file refuses any entry with no basis
# and reports every use on every run.
THIRD_PARTY_DECLARATIONS = {"pii-declared-third-party.json"}

# A wa.me short link carries no digits, so the only way to record where it goes
# is to write the number it actually resolves to. brand-identity.json keeps those
# under policy.whatsappShortLinks; that block is a defect record, not a route.
# The compensating control is ops/check_wa_links.py, which refuses to let any such
# link appear in public/ or server/, and fails the build if it is not declared here.
DEFECT_RECORD_PREFIX = "brand-identity.json.policy.whatsappShortLinks"


def walk(node, path, hits, key=None):
    if isinstance(node, dict):
        for name, value in node.items():
            walk(value, f"{path}.{name}", hits, name)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            walk(value, f"{path}[{index}]", hits, key)
    elif isinstance(node, str):
        if key in ALLOWED_KEYS or path.startswith(DEFECT_RECORD_PREFIX):
            return
        for match in PHONE.findall(node):
            if match not in APPROVED:
                hits.append((path, key, match))


def main() -> int:
    hits = []
    for file in sorted(CONFIG.rglob("*")):
        if not file.is_file():
            continue
        relative = file.relative_to(CONFIG).as_posix()
        # Checked before the suffix branches, because this file is .json and an
        # elif under the JSON branch would never be reached for it. The first
        # version of this exemption sat there and changed nothing at all.
        if relative in THIRD_PARTY_DECLARATIONS:
            continue
        text = file.read_text(encoding="utf-8", errors="ignore")
        if file.suffix == ".json":
            try:
                walk(json.loads(text), relative, hits)
            except json.JSONDecodeError as error:
                print(f"FAIL: {relative} is not valid JSON: {error}")
                return 1
        elif relative in PATH_LISTS:
            continue
        elif relative not in ALLOWED_FILES:
            for match in PHONE.findall(text):
                if match not in APPROVED:
                    hits.append((relative, "text", match))

    if hits:
        print(f"FAIL: {len(hits)} non-approved number(s) in config/")
        for path, key, value in hits:
            print(f"  {path} ({key}) -> {value}")
        return 1

    print(f"PASS: every routing number in config/ is an approved number "
          f"(master {_master_local()})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
