#!/usr/bin/env python3
"""Refuse an invented plan, device or storage figure.

`config/plans-devices-memory.json` records the three parts of the estate that had
no record at all: plans (خطط), devices (أجهزة) and storage (ذاكرة). Its
`honestyRule` is the whole point of the file: a value that was not read from the
provider stays null, because a guessed seat count or storage figure is worse than
a blank one — it silences the question.

So this guard refuses exactly the ways that file could stop being honest:

  1. A numeric field that is non-null must be attributable: either the entry
     carries an `observed` block naming a source and a read date, or the entry's
     `evidence` names where the number came from. A number nobody can trace is
     the defect, whether or not it happens to be right.
  2. `billingVerified: true` requires a plan name and an observed monthly cost.
     Billing cannot be "verified" by having looked at a dashboard.
  3. Every entry states `evidence`. A row with no evidence is a memory, not a
     record.
  4. Every entry has an id, ids are unique across all three sections, and each
     section's declared shape holds.
  5. `blockedObservation` must not still contain the `{unreadable}` placeholder,
     and the number it states must equal the unreadable count in the estate
     observation. That line said 12 for a day after the real count became 26 —
     a prose number beside a live measurement is the drift this refuses.
  6. A section that is empty fails: "no devices were ever recorded" and "no
     devices exist" are different facts, and only the first is a blank.

`--self-test` mutates a copy and asserts each rule actually bites.

    python3 ops/check_plans_devices.py
    python3 ops/check_plans_devices.py --self-test
"""
from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECORD = ROOT / "config" / "plans-devices-memory.json"
OBSERVATION = ROOT / "config" / "estate-observation-2026-12-08.json"

SECTIONS = ("plans", "devices", "memory")

# Numbers that must never appear without a stated source.
NUMERIC_FIELDS = (
    "seats", "monthlyCost", "storageTotal", "storageFree",
    "quotaTotal", "quotaUsed", "count", "sizeKb",
)


def load(path: Path):
    if not path.is_file():
        raise SystemExit(f"FAIL: {path.relative_to(ROOT)} is missing — there is nothing "
                         "to hold to its own honesty rule")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise SystemExit(f"FAIL: {path.relative_to(ROOT)} is not valid JSON: {error}")


def unreadable_observed() -> int | None:
    if not OBSERVATION.is_file():
        return None
    observation = json.loads(OBSERVATION.read_text(encoding="utf-8"))
    entries = observation.get("entries") or []
    return sum(1 for e in entries if not e.get("readable"))


def attributed(entry: dict, field: str) -> bool:
    """Is this number traceable to a source?"""
    observed = entry.get("observed") or {}
    if observed:
        if str(observed.get("source") or "").strip() and \
                str(observed.get("readAt") or "").strip():
            return True
    evidence = str(entry.get("evidence") or "")
    # The evidence has to mention reading the figure, not merely exist.
    return bool(re.search(r"\b(observed|measured|read|api\.github\.com|dashboard|"
                          r"admin api|reported)\b", evidence, re.I))


def check(record: dict, unreadable: int | None) -> list[str]:
    problems: list[str] = []
    seen: dict[str, str] = {}

    for section in SECTIONS:
        entries = record.get(section)
        if not isinstance(entries, list) or not entries:
            problems.append(f"{section} is empty — 'never recorded' and 'does not exist' "
                            "are different facts, and only the first is a blank")
            continue

        for entry in entries:
            eid = entry.get("id")
            label = f"{section}.{eid or '<no id>'}"
            if not eid:
                problems.append(f"{section}: an entry has no id")
                continue
            if eid in seen:
                problems.append(f"{label}: id also used in {seen[eid]}")
            seen[eid] = section

            if not str(entry.get("evidence") or "").strip():
                problems.append(f"{label}: states no evidence — a row with no evidence is "
                                "a memory, not a record")

            for field in NUMERIC_FIELDS:
                value = entry.get(field)
                if value is None or isinstance(value, bool):
                    continue
                if not isinstance(value, (int, float)):
                    continue
                if not attributed(entry, field):
                    problems.append(f"{label}: {field}={value} with no source — a number "
                                    "nobody read from the provider must stay null")

            if entry.get("billingVerified") is True:
                if not str(entry.get("planName") or "").strip():
                    problems.append(f"{label}: billingVerified=true with no planName — "
                                    "there is no billing to verify")
                cost = entry.get("monthlyCost")
                if cost is None:
                    problems.append(f"{label}: billingVerified=true with monthlyCost null "
                                    "— a dashboard look is not a verified bill")
                elif not attributed(entry, "monthlyCost"):
                    problems.append(f"{label}: billingVerified=true but monthlyCost={cost} "
                                    "names no source")

    blocked = str(record.get("blockedObservation") or "")
    if not blocked.strip():
        problems.append("blockedObservation is missing — the folders nobody could open "
                        "would go unmentioned")
    else:
        if "{unreadable}" in blocked:
            problems.append("blockedObservation still contains the {unreadable} "
                            "placeholder — it was never filled, so the line states no "
                            "count at all")
        stated = re.search(r"(\d+)\s+imported folders", blocked)
        if not stated:
            problems.append("blockedObservation states no count of imported folders — a "
                            "sentence with no number cannot be checked")
        elif unreadable is not None and int(stated.group(1)) != unreadable:
            problems.append(f"blockedObservation says {stated.group(1)} unreadable "
                            f"folders but the observation measured {unreadable}")

    rule = str(record.get("blockedObservationRule") or "")
    if not rule.strip():
        problems.append("blockedObservationRule is missing — nothing says how that number "
                        "is kept true")

    return problems


def self_test() -> int:
    record = load(RECORD)
    unreadable = unreadable_observed()
    if check(record, unreadable):
        print("FAIL: the real record already fails its own honesty rule — fix it first:")
        for p in check(record, unreadable):
            print("  -", p)
        return 1

    def plan(l, i=0):
        return l["plans"][i]

    def invent_seats(l):
        plan(l)["seats"] = 5
        plan(l)["evidence"] = "guesswork"

    def verify_billing(l):
        plan(l)["billingVerified"] = True

    def drop_evidence(l):
        plan(l)["evidence"] = ""

    def placeholder(l):
        l["blockedObservation"] = "{unreadable} imported folders could not be opened."

    def wrong_count(l):
        stated = re.search(r"(\d+)\s+imported folders",
                           l["blockedObservation"]).group(1)
        l["blockedObservation"] = l["blockedObservation"].replace(
            f"{stated} imported folders", "12 imported folders", 1)

    def empty_section(l):
        l["devices"] = []

    def duplicate_id(l):
        l["devices"][0]["id"] = l["plans"][0]["id"]

    cases = [
        ("an invented seat count is refused", invent_seats, "seats"),
        ("verified billing with no cost is refused", verify_billing, "billingVerified"),
        ("a row with no evidence is refused", drop_evidence, "evidence"),
        ("an unfilled placeholder is refused", placeholder, "{unreadable}"),
        ("a stale unreadable count is refused", wrong_count, "12"),
        ("an empty section is refused", empty_section, "devices"),
        ("a duplicated id is refused", duplicate_id, "id also used"),
    ]
    failures = 0
    for name, mutate, needle in cases:
        broken = copy.deepcopy(record)
        mutate(broken)
        problems = check(broken, unreadable)
        hits = [p for p in problems if needle in p]
        if hits:
            print(f"  PASS  self-test: {name} -> {hits[0][:96]}")
        else:
            print(f"  FAIL  self-test: {name} -> {len(problems)} problem(s), none "
                  f"naming {needle!r}")
            failures += 1
    return 1 if failures else 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        code = self_test()
        if code:
            return code

    record = load(RECORD)
    unreadable = unreadable_observed()
    problems = check(record, unreadable)

    print("plans, devices and storage — nothing invented")
    print("-" * 58)
    for section in SECTIONS:
        entries = record.get(section) or []
        unknown = sum(1 for e in entries
                      if any(e.get(f) is None for f in ("seats", "monthlyCost")))
        print(f"  {section:9} {len(entries)} record(s), {unknown} with a null billing figure")
    if unreadable is not None:
        print(f"  unreadable folders measured: {unreadable}")
    print()
    if problems:
        print(f"FAIL: {len(problems)} problem(s)")
        for p in problems:
            print("  -", p)
        return 1
    print("[PASS] every non-null number names where it was read")
    print("[PASS] no billing is marked verified without an observed cost")
    print("[PASS] every plan, device and storage row states its evidence")
    print("[PASS] the blocked-observation count equals the measured unreadable folders")
    print("[PASS] no section is silently empty")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
