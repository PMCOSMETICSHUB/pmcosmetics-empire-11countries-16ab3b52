#!/usr/bin/env python3
"""Derive the estate census from the observation. Nothing is typed twice.

The 2026-12-08 census recorded 34 readable and 12 unreadable. Re-measuring every
entry by calling list_items() on all 46 ids found 20 readable and 26 unreadable.
The census had not invented its 12: those were the twelve that failed the first
time. It simply never re-asked the other twenty-two, and a number nobody re-asks
becomes a fact in a report.

Then the same mistake happened one layer up: hand-writing the corrected name
tally for this file produced Documents 7 / Downloads 5, while the ids say 9 and 4.
Nothing here is written by hand any more. This script reads the observation and
computes every count in the derived census, including the per-name breakdowns.

    python3 ops/rebuild_estate_census.py            # print the derived census
    python3 ops/rebuild_estate_census.py --write    # rewrite the derived file

Exit 1 if the observation contradicts itself (duplicate ids, an unreadable entry
that also claims a root listing, totals that do not add up).
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OBSERVATION = ROOT / "config" / "estate-observation-2026-12-08.json"
DERIVED = ROOT / "config" / "estate-census-derived-2026-12-08.json"


def load_observation(path: Path = OBSERVATION) -> dict:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def derive(observation: dict) -> dict:
    """Compute every census number from the observation. Pure; no I/O."""
    entries = observation["entries"]

    ids = [entry["id"] for entry in entries]
    duplicated = [item for item, times in Counter(ids).items() if times > 1]
    if duplicated:
        raise ValueError(f"duplicate ids in the observation: {duplicated}")

    for entry in entries:
        readable = entry["readable"]
        if entry["kind"] == "project":
            has_count = "rootEntryCount" in entry
            if readable and not has_count:
                raise ValueError(
                    f"{entry['id']} is marked readable but carries no rootEntryCount — "
                    "a readable folder whose listing was never recorded cannot be told "
                    "from one that was never opened"
                )
            if not readable and has_count:
                raise ValueError(
                    f"{entry['id']} is marked unreadable yet carries a rootEntryCount"
                )
        else:
            has_counts = "collectionCounts" in entry
            if readable and not has_counts:
                raise ValueError(
                    f"{entry['id']} is a readable collection with no collectionCounts — "
                    "the app reports scriptCount/browserCount for collections, so "
                    "'readable' without them is an unrecorded measurement"
                )
            if not readable and has_counts:
                raise ValueError(
                    f"{entry['id']} is an unreadable collection carrying counts"
                )

    readable_entries = [entry for entry in entries if entry["readable"]]
    unreadable_entries = [entry for entry in entries if not entry["readable"]]

    readable_projects = [e for e in readable_entries if e["kind"] == "project"]
    readable_collections = [e for e in readable_entries if e["kind"] == "collection"]
    empty_readable = [e for e in readable_projects if e.get("rootEntryCount") == 0]

    total = len(entries)
    if len(readable_entries) + len(unreadable_entries) != total:
        raise ValueError("readable + unreadable does not equal the observed total")
    if len(readable_projects) + len(readable_collections) != len(readable_entries):
        raise ValueError("readable projects + collections does not equal the readable total")

    by_name_readable = Counter(e["name"] for e in readable_entries)
    by_name_unreadable = Counter(e["name"] for e in unreadable_entries)

    return {
        "schemaVersion": 1,
        "derivedFrom": str(OBSERVATION.relative_to(ROOT)),
        "observedAt": observation["observedAt"],
        "generatedBy": "ops/rebuild_estate_census.py",
        "why": observation["method"],
        "counts": {
            "observed": total,
            "readable": len(readable_entries),
            "unreadable": len(unreadable_entries),
            "readableProjects": len(readable_projects),
            "readableCollections": len(readable_collections),
            "emptyReadable": len(empty_readable),
        },
        "arithmetic": {
            "total": f"{len(readable_entries)} readable + {len(unreadable_entries)} unreadable = {total}",
            "readable": f"{len(readable_projects)} projects + {len(readable_collections)} collections = {len(readable_entries)}",
        },
        "readableByName": dict(sorted(by_name_readable.items())),
        "unreadableByName": dict(sorted(by_name_unreadable.items())),
        "namesSum": {
            "readable": sum(by_name_readable.values()),
            "unreadable": sum(by_name_unreadable.values()),
            "note": "These are computed now, not written. The first hand-written attempt at this file said Documents 7 and Downloads 5 for the unreadable set while the ids said 9 and 4.",
        },
        "emptyReadableIds": [e["id"] for e in empty_readable],
        "readableIds": [e["id"] for e in readable_entries],
        "unreadableIds": [e["id"] for e in unreadable_entries],
    }


def main(argv: list[str]) -> int:
    observation = load_observation()
    derived = derive(observation)

    if "--write" in argv:
        with open(DERIVED, "w", encoding="utf-8") as handle:
            json.dump(derived, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        print(f"wrote {DERIVED.relative_to(ROOT)}")
        return 0

    if "--check" in argv:
        # The point of this mode: a derived file that has drifted from its
        # observation is exactly how 34/12 survived. Compare, do not rewrite.
        if not DERIVED.exists():
            print(f"FAIL {DERIVED.relative_to(ROOT)} is missing — run --write")
            return 1
        try:
            on_disk = json.loads(DERIVED.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            print(f"FAIL the derived census cannot be read: {error}")
            return 1
        if on_disk != derived:
            differing = sorted(
                key for key in set(on_disk) | set(derived)
                if on_disk.get(key) != derived.get(key)
            )
            print(f"FAIL {DERIVED.relative_to(ROOT)} disagrees with the observation in: {differing}")
            print("run python3 ops/rebuild_estate_census.py --write and commit the result")
            return 1
        print(f"PASS derived census matches the observation — {derived['arithmetic']['total']}")
        return 0

    print(json.dumps(derived, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
