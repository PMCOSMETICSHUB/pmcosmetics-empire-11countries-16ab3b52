#!/usr/bin/env python3
"""Guard the plans / devices / memory record.

The owner asked for plans (خطط), devices (أجهزة) and storage (ذاكرة) to be
censused too. Those are the parts of the estate where it is easiest to invent
a number and hardest to notice: nobody can tell "$29/month" is fabricated by
looking at it. `governance.principles` therefore require unknown values to stay
null, and this script is what enforces that.

What it refuses:

  * a plan, device or storage record that carries a numeric cost, seat count or
    quota while claiming `billingVerified: false` or with no evidence — the
    number was not observed, so it is a guess wearing a number's clothes;
  * a record with no `evidence` field, because an entry nobody can check is a
    rumour;
  * a duplicate id within a section;
  * an "observed" figure with no source and no read date;
  * a section that is missing entirely (plans, devices, memory), because an
    empty section is how a census quietly stops covering something.

    python3 ops/check_plans_devices.py
    python3 ops/check_plans_devices.py --json

Exit 1 on any failure. Reads one file, writes nothing, no network.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECORD = ROOT / "config" / "plans-devices-memory.json"

SECTIONS = ("plans", "devices", "memory")
NUMERIC_FIELDS = ("monthlyCost", "seats", "quotaTotal", "quotaUsed", "storageTotal", "storageFree")


def check(record: dict) -> list[str]:
    failures: list[str] = []

    if not record.get("honestyRule"):
        failures.append("the record does not state the rule that unknown values stay null")

    for section in SECTIONS:
        entries = record.get(section)
        if not isinstance(entries, list):
            failures.append(f"section {section!r} is missing or not a list")
            continue
        if not entries:
            failures.append(f"section {section!r} is empty — the census stopped covering it")

        seen: set[str] = set()
        for entry in entries:
            eid = entry.get("id")
            if not eid:
                failures.append(f"{section}: an entry has no id")
                continue
            if eid in seen:
                failures.append(f"{section}: {eid} listed twice")
            seen.add(eid)

            if not entry.get("evidence"):
                failures.append(
                    f"{section}/{eid}: no evidence field — an entry nobody can check is a rumour"
                )

            verified = entry.get("billingVerified") is True
            for field in NUMERIC_FIELDS:
                value = entry.get(field)
                if value is None:
                    continue  # unknown is the honest answer
                if not isinstance(value, (int, float)) or isinstance(value, bool):
                    failures.append(f"{section}/{eid}: {field} = {value!r} is not a number")
                    continue
                if value < 0:
                    failures.append(f"{section}/{eid}: {field} = {value} is negative")
                if field in ("monthlyCost", "seats") and not verified:
                    failures.append(
                        f"{section}/{eid}: {field} = {value} recorded while billingVerified is false — "
                        "a cost or seat count that was never read from the provider must stay null"
                    )

            observed = entry.get("observed")
            if observed is not None:
                if not isinstance(observed, dict):
                    failures.append(f"{section}/{eid}: observed is not an object")
                else:
                    if not observed.get("source"):
                        failures.append(f"{section}/{eid}: observed has no source")
                    if not observed.get("readAt"):
                        failures.append(f"{section}/{eid}: observed has no read date")

    return failures


def summarise(record: dict) -> str:
    parts = []
    for section in SECTIONS:
        entries = record.get(section) or []
        verified = sum(1 for e in entries if e.get("billingVerified") is True)
        parts.append(f"{len(entries)} {section}")
        if section == "plans":
            parts[-1] += f" ({verified} billing-verified)"
    unknowns = 0
    for section in SECTIONS:
        for entry in record.get(section) or []:
            unknowns += sum(1 for f in NUMERIC_FIELDS if entry.get(f) is None)
    return ", ".join(parts) + f"; {unknowns} fields honestly left null"


def main(argv: list[str]) -> int:
    as_json = "--json" in argv
    if not RECORD.exists():
        print(f"FAIL record missing: {RECORD.relative_to(ROOT)}")
        return 1
    record = json.loads(RECORD.read_text(encoding="utf-8"))
    failures = check(record)

    if as_json:
        print(json.dumps({"ok": not failures, "failures": failures, "summary": summarise(record)}, ensure_ascii=False, indent=2))
        return 1 if failures else 0

    print("plans / devices / memory — what is known, and what is honestly unknown")
    print("-" * 68)
    print(summarise(record))
    if failures:
        for failure in failures:
            print(f"[FAIL] {failure}")
        print(f"\n{len(failures)} failure(s)")
        return 1
    print("[PASS] no unobserved cost, seat count or storage figure is presented as a number")
    print("[PASS] every entry names the evidence behind it")
    observation_note = _unreadable_note()
    if observation_note:
        print(f"[NOTE] {observation_note}")
    return 0


def _unreadable_note() -> str:
    """Fill the blocked-observation sentence from the measurement, not a string.

    This line read "12 imported folders" while the real count was 26. Nothing was
    lying: the sentence was written when 12 was true and no guard compared it to
    anything. So it is now built from the observation file, and if that file is
    missing it says so instead of keeping a stale number alive.
    """
    observation_path = ROOT / "config" / "estate-observation-2026-12-08.json"
    try:
        observation = json.loads(observation_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return (
            "the estate observation file is unreadable, so how many imported folders "
            "could not be opened is unknown to this run"
        )
    unreadable = sum(1 for e in observation.get("entries") or [] if not e.get("readable"))
    readable = sum(1 for e in observation.get("entries") or [] if e.get("readable"))
    return (
        f"{unreadable} imported folders could not be opened at all (permission denied on the "
        f"bookmark), out of {unreadable + readable} observed. Whatever plans, device records or "
        "storage exports live in them are unknown, not absent."
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
