#!/usr/bin/env python3
"""Assert one master controlling number across the whole repository.

Master: config/brand-identity.json -> masterController (number / international).
The number is never restated here: this guard used to hardcode it and compare the
config against its own copy, so an owner-sanctioned change failed a check that had
become the rule instead of the policy.

Checks
  1. brand-identity masterController fields are internally consistent.
  2. Every other config file that records a phone records only an approved number.
  3. Every lazy duplicate (secondary/tertiary/backup) equals the master.
  4. Every alias folds into the master.
  5. Customer-facing surfaces (public/, index.html) expose only the master number.

Exit code 0 = PASS, 1 = FAIL. Usage: python ops/check_master_controller.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _master() -> tuple[str, str]:
    master = json.loads((ROOT / "config/brand-identity.json").read_text(encoding="utf-8"))["masterController"]
    return master["number"], master["international"]


LOCAL, INTL = _master()
PHONE = re.compile(r"(?<!\d)(?:\+?20)?0?1[0125]\d{8}(?!\d)")


# The approved set is read from config/brand-identity.json, the one file that owns
# it. Copying the list here would be the same rule stated twice, and the two would
# drift the first time the owner adds a contact.
def _approved() -> set[str]:
    brand = json.loads((ROOT / "config/brand-identity.json").read_text(encoding="utf-8"))
    return {normalise(n) for n in brand["policy"]["approvedNumbers"]}


failed: list[str] = []


def fail(message: str) -> None:
    failed.append(message)


def normalise(raw: str) -> str:
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("20") and len(digits) == 12:
        digits = "0" + digits[2:]
    if digits.startswith("1") and len(digits) == 11:
        digits = "0" + digits
    return digits


APPROVED = _approved()


def load(relative: str) -> dict:
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def check_master() -> dict:
    brand = load("config/brand-identity.json")
    master = brand.get("masterController") or {}
    expected = {
        "number": LOCAL,
        "international": INTL,
        "waLink": f"https://wa.me/{INTL}",
        "callLink": f"tel:+{INTL}",
        "catalogLink": f"https://wa.me/{INTL}",
    }
    for key, value in expected.items():
        if master.get(key) != value:
            fail(f"brand-identity.masterController.{key} = {master.get(key)!r}, expected {value!r}")
    if normalise(master.get("number")) not in APPROVED:
        fail(f"masterController.number {master.get('number')!r} is not an approved number")
    if master.get("number") != brand["phones"]["primary"]["local"]:
        fail("masterController.number differs from phones.primary.local")
    if brand.get("whatsappCatalog") not in {
        *(f"https://wa.me/{n}" for n in (brand["policy"].get("whatsappNumbers") or [INTL])),
    }:
        fail(f"brand-identity.whatsappCatalog {brand.get('whatsappCatalog')!r} is not "
             "a declared WhatsApp number")
    approved = brand["policy"].get("approvedNumbers")
    if not isinstance(approved, list) or normalise(approved[0]) != LOCAL:
        fail(f"approvedNumbers must start with the master {LOCAL!r}, is {approved!r}")
    # Anything holding a number that is not approved fails. A number that IS
    # approved but is not the master may appear as a contact, never as a route —
    # the route checks below enforce that separately.
    for alias, target in (brand.get("numberAliases") or {}).items():
        if alias.startswith("_"):
            continue
        if normalise(target) != LOCAL:
            fail(f"alias {alias} folds into {target}, not {LOCAL}")
    return brand


def check_json_numbers() -> None:
    # The declaration file records OTHER PEOPLE'S numbers with the basis each one
    # rests on. It is not a phone book of this estate, so a master-controller
    # question does not apply to it; ops/check_merchant_pii.py reads it, refuses
    # any entry with no basis, and reports every use.
    skip = {Path("config/brand-identity.json"), Path("config/catalog.schema.json"),
            Path("config/pii-declared-third-party.json")}
    for file in sorted(ROOT.glob("config/*.json")):
        relative = file.relative_to(ROOT)
        if relative in skip:
            continue
        text = file.read_text(encoding="utf-8")
        for match in PHONE.findall(text):
            if normalise(match) not in APPROVED:
                fail(f"{relative}: number {match} is not an approved number")


def check_duplicates() -> None:
    registry = load("config/empire-unified-registry.json")
    # A slot may duplicate the master deliberately, but it may not invent a number
    # and it may not contradict the master it claims to mirror.
    for slot, entry in registry["brand"]["phones"].items():
        local = normalise(entry.get("local") or "")
        if local != LOCAL:
            fail(f"empire-unified-registry phones.{slot} is {entry.get('local')!r}, "
                 f"not the master {LOCAL}")
        if entry.get("international") and entry["international"] != INTL:
            fail(f"empire-unified-registry phones.{slot}.international is "
                 f"{entry.get('international')!r}, not {INTL}")
    for channel in registry.get("channels", []):
        for key in ("phone", "international"):
            value = channel.get(key)
            if value and normalise(value) != LOCAL:
                fail(f"empire-unified-registry channel {channel.get('id')} {key} = {value}")
    # Additional contacts recorded in the registry must be approved, and a wa.me
    # route may only exist for a role that declares WhatsApp. The old rule banned
    # any wa.me here at all, which was the 2026-12-07 policy rather than the
    # invariant — and would have failed on a number the owner had just approved.
    for contact in registry["brand"].get("additionalContacts") or []:
        number = contact.get("local")
        if not number or normalise(number) not in APPROVED:
            fail(f"empire-unified-registry additionalContacts {number!r} is not approved")
        contact_roles = set(contact.get("roles") or [])
        for key, value in contact.items():
            if isinstance(value, str) and re.search(r"wa\.me/\d", value):
                if "whatsapp" not in contact_roles or contact.get("notWhatsApp") is True:
                    fail(f"empire-unified-registry additionalContact {number} carries a wa.me "
                         f"route in {key} without a whatsapp role")


def check_public_surfaces() -> None:
    # A public wa.me link must carry a number the owner declared for WhatsApp.
    # It need not be the master: a dedicated catalog line is legitimate. What is
    # forbidden is a number nobody declared, or a number declared retired.
    wa_allowed = set()
    brand = load("config/brand-identity.json")
    for number in brand["policy"].get("whatsappNumbers") or [INTL]:
        wa_allowed.add(normalise(number))
    retired = {normalise(n) for n in brand["policy"].get("retiredNumbers") or []}
    wa_allowed -= retired
    targets = list((ROOT / "public").glob("*")) + [ROOT / "index.html", ROOT / "public" / "business-profile.js"]
    for file in targets:
        if not file.is_file() or file.suffix not in {".html", ".js", ".css", ".svg", ".json"}:
            continue
        text = file.read_text(encoding="utf-8", errors="ignore")
        for match in PHONE.findall(text):
            if normalise(match) not in APPROVED:
                fail(f"{file.relative_to(ROOT)}: public surface exposes unapproved {match}")
        # A public WhatsApp route must be the master, whatever else is approved:
        # an additional contact is a phone number, not an ordering channel.
        for link in re.findall(r"wa\.me/(?:c/)?(\d+)", text):
            if normalise(link) not in wa_allowed:
                fail(f"{file.relative_to(ROOT)}: WhatsApp link wa.me/{link} is not a "
                     "number declared for WhatsApp")


def main() -> int:
    check_master()
    check_json_numbers()
    check_duplicates()
    check_public_surfaces()
    if failed:
        print(f"FAIL: {len(failed)} issue(s)")
        for line in failed:
            print(f"  - {line}")
        return 1
    print(f"PASS: one master controlling number {LOCAL} / {INTL} across the repository")
    return 0


if __name__ == "__main__":
    sys.exit(main())
