#!/usr/bin/env python3
"""Step 25 asks: does this checkout hold nothing that exists only in a mirror?

`config/mirror-parity.json` records four other repositories of the same owner,
compared file by file against this one. The dangerous direction is one-way:

  a file a mirror holds and this checkout does NOT  ->  it could be the only copy
  a file that differs                               ->  the two have drifted apart

Both were reviewed on 2026-12-09 and written down: "NOTHING ABSENT (every gap
reviewed)" for the real mirror, and "DIFFERENT PROJECT — not a mirror, its files
were never ours" for the three that are not the same project at all. This guard
holds the record to that: it may not silently stop being true.

The classification is the substance. Three repositories here are not mirrors:
`PM-COSMETICS-HUB`, `Pmcosmetics` and `-P.M-Cosmetics` share a handful of file
names with this project and nothing else — 0 files identical, and every "absent"
entry is a file that was never ours. Calling those gaps missing work would invent
an obligation, so `kind: DIFFERENT PROJECT` is accepted ONLY when `same` is 0,
because one identical file would mean the two really do share lineage.

The failure that is not allowed:
  * a record marked MIRROR with an unreviewed absent file. An absent file with no
    review is the only copy of something, and nobody noticed.
  * a record whose verdict claims nothing is absent while `absent` is non-empty.
  * a DIFFERENT PROJECT record with identical files — that is a mirror in denial.

It makes no network request. It cannot know whether a mirror still exists; it knows
whether the record still says what it said, and stops the day it stops.

    python3 ops/check_mirror_parity.py
    python3 ops/check_mirror_parity.py --self-test
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECORD = ROOT / "config" / "mirror-parity.json"

KINDS = {"MIRROR", "DIFFERENT PROJECT"}
# A reviewed gap must be accounted for. These are the reasons a mirror may hold
# something this checkout does not, and an entry outside them is a finding.
REVIEWED_ABSENT = {"relocated", "ignored-scaffolding", "case-variant"}


def load() -> dict:
    if not RECORD.is_file():
        raise SystemExit("FAIL: config/mirror-parity.json is missing — a parity claim "
                         "with no record has verified nothing")
    try:
        return json.loads(RECORD.read_text(encoding="utf-8"))
    except ValueError as error:
        raise SystemExit(f"FAIL: config/mirror-parity.json is not JSON: {error}")


def check(data: dict) -> list[str]:
    problems: list[str] = []
    mirrors = data.get("mirrors")
    if not isinstance(mirrors, list) or not mirrors:
        return ["config/mirror-parity.json holds no mirrors — nothing was compared"]

    local = data.get("localFileCount")
    if not isinstance(local, int) or local < 1:
        problems.append("localFileCount is missing or zero — a parity record that does "
                        "not say how much of this checkout it compared proves nothing")

    for index, mirror in enumerate(mirrors):
        repo = mirror.get("repo")
        where = f"mirrors[{index}] ({repo or 'unnamed'})"
        if not isinstance(repo, str) or "/" not in repo:
            problems.append(f"{where} is not an owner/repo name")
            continue

        kind = mirror.get("kind")
        if kind not in KINDS:
            problems.append(f"{where} kind {kind!r} is not one of {sorted(KINDS)} — an "
                            "unclassified repository has no rule to hold it to")

        absent = mirror.get("absent") or []
        differs = mirror.get("differs") or []
        same = mirror.get("same")
        files = mirror.get("files")
        verdict = mirror.get("verdict")
        reviewed = mirror.get("absentReviewed") or {}

        if not isinstance(files, int) or files < 0:
            problems.append(f"{where} does not record how many files the mirror holds")
        if not isinstance(same, int) or same < 0:
            problems.append(f"{where} does not record how many files are identical")
        if isinstance(files, int) and isinstance(same, int) and same > files:
            problems.append(f"{where} claims {same} identical of {files} files — more "
                            "agreement than there are files")

        if kind == "MIRROR":
            unreviewed = [p for p in absent if p not in reviewed]
            for path in unreviewed:
                problems.append(f"{where} is a MIRROR and {path!r} exists only there, "
                                "with no review — that may be the only copy of it")
            for path, reason in reviewed.items():
                if path not in absent:
                    problems.append(f"{where} reviews {path!r} as absent, but that path "
                                    "is not in the absent list")
                    continue
                # A review is either a bare classification token, or an object holding
                # the classification AND the sentence that justifies it. Requiring a
                # token alone accepts "relocated" with no reason; requiring prose alone
                # accepts a sentence nothing can check. It takes both.
                if isinstance(reason, dict):
                    token = reason.get("reviewedAs")
                    why = reason.get("why")
                    if token not in REVIEWED_ABSENT:
                        problems.append(
                            f"{where} reviews {path!r} as {token!r}, which is not one of "
                            f"{sorted(REVIEWED_ABSENT)}")
                    if not isinstance(why, str) or len(why.strip()) < 40:
                        problems.append(
                            f"{where} reviews {path!r} with no usable reason — a "
                            "classification without a why cannot be audited")
                elif reason not in REVIEWED_ABSENT:
                    problems.append(f"{where} reviews {path!r} as {reason!r}, which is "
                                    f"not one of {sorted(REVIEWED_ABSENT)}")
            if absent and isinstance(verdict, str) and "NOTHING ABSENT" in verdict.upper():
                if len(reviewed) != len(absent):
                    problems.append(f"{where} verdict says NOTHING ABSENT while {len(absent)} "
                                    f"path(s) are absent and {len(reviewed)} reviewed")
            if not isinstance(verdict, str) or not verdict.strip():
                problems.append(f"{where} has no verdict in words — a count is not a "
                                "judgement a reader can act on")

        if kind == "DIFFERENT PROJECT":
            if same:
                problems.append(f"{where} is marked DIFFERENT PROJECT but holds {same} "
                                "identical file(s) — that is a mirror in denial, and "
                                "calling it a different project hides the shared lineage")
            if not isinstance(verdict, str) or "DIFFERENT" not in verdict.upper():
                problems.append(f"{where} is kind DIFFERENT PROJECT but its verdict does "
                                "not say so in words")
            # Its absent files are, by definition, not ours; reviewed or not.
            for path in absent:
                reason = reviewed.get(path)
                if isinstance(reason, dict):
                    if reason.get("reviewedAs") not in REVIEWED_ABSENT:
                        problems.append(
                            f"{where} reviews {path!r} as {reason.get('reviewedAs')!r}, "
                            "which is not a recognised reason")
                elif reason is not None and reason not in REVIEWED_ABSENT:
                    problems.append(f"{where} reviews {path!r} as {reason!r}, "
                                    "which is not a recognised reason")

        # The strongest check available without a network: a path recorded as absent
        # must actually be absent from THIS checkout. Two of them were not, which is
        # how this guard found the record's real defect rather than only re-reading it.
        for path in absent:
            if (ROOT / path).exists():
                problems.append(
                    f"{where} records {path!r} as absent, but that path exists in this "
                    "checkout — move it to absentSinceRestored with the date it came "
                    "back, rather than leaving a stale gap that reads as a loss")

        since_restored = mirror.get("absentSinceRestored") or {}
        for path in since_restored:
            if not (ROOT / path).exists():
                problems.append(
                    f"{where} says {path!r} was restored, but it is not in this "
                    "checkout — a restoration that did not happen is another stale row")

        scaffolding = mirror.get("ignoredScaffolding")
        if isinstance(scaffolding, int) and scaffolding > (files or 0):
            problems.append(f"{where} ignores {scaffolding} scaffolding files out of "
                            f"{files} — the comparison covers almost nothing")

        if differs and (files or 0) and len(differs) > files:
            problems.append(f"{where} records {len(differs)} differing files of {files}")

    return problems


def self_test() -> int:
    real = load()
    if check(real):
        print("FAIL: the parity record already violates its own rules — fix it first:")
        for p in check(real):
            print("  -", p)
        return 1

    ok = fail = 0

    def case(name, mutate, expect):
        nonlocal ok, fail
        copy = json.loads(json.dumps(real))
        mutate(copy)
        found = check(copy)
        good = (not found) if expect is None else any(expect in p for p in found)
        if good:
            ok += 1
            print(f"  PASS  {name}")
        else:
            fail += 1
            print(f"  FAIL  {name} -> {found[:2]}")

    def mirror_record(d):
        return next(m for m in d["mirrors"] if m.get("kind") == "MIRROR")

    def other_record(d):
        return next(m for m in d["mirrors"] if m.get("kind") == "DIFFERENT PROJECT")

    case("a mirror with an unreviewed absent file is caught",
         lambda d: mirror_record(d)["absent"].append("ops/only_in_the_mirror.py"),
         "with no review")
    case("a reviewed absent file that is not in the absent list is caught",
         lambda d: mirror_record(d).__setitem__(
             "absentReviewed", {"ops/ghost.py": "relocated"}),
         "is not in the absent list")
    case("a review with a classification but no reason is caught",
         lambda d: mirror_record(d)["absentReviewed"].__setitem__(
             mirror_record(d)["absent"][0], {"reviewedAs": "ignored-scaffolding"}),
         "with no usable reason")
    case("an unrecognised review reason is caught",
         lambda d: mirror_record(d)["absentReviewed"].__setitem__(
             mirror_record(d)["absent"][0], "looked-fine"),
         "not one of")
    def claim_nothing_absent(d):
        # Two mutations, because the rule needs both: a verdict that claims a review,
        # and a path that has none. Setting only the verdict made this case pass
        # vacuously the moment the real record had as many reviews as absent paths —
        # the case was green because it had nothing left to catch, which is the
        # failure mode a self-test exists to make impossible.
        record = mirror_record(d)
        record["absent"].append("ops/zz_unreviewed_gap.py")
        record["verdict"] = "NOTHING ABSENT"

    case("a verdict claiming nothing absent while paths are unreviewed is caught",
         claim_nothing_absent,
         "verdict says NOTHING ABSENT")
    case("a DIFFERENT PROJECT holding identical files is caught",
         lambda d: other_record(d).__setitem__("same", 3),
         "mirror in denial")
    case("an unclassified repository is caught",
         lambda d: other_record(d).__setitem__("kind", "PROBABLY"),
         "is not one of")
    case("a record with no local count is caught",
         lambda d: d.__setitem__("localFileCount", 0),
         "does not say how much")
    case("an empty record is caught",
         lambda d: d.__setitem__("mirrors", []),
         "holds no mirrors")
    case("an absent path that exists here is caught",
         lambda d: mirror_record(d)["absentReviewed"].__setitem__(
             "README.md", "relocated")
         or mirror_record(d)["absent"].append("README.md"),
         "but that path exists in this checkout")
    case("a since-restored path that is gone is caught",
         lambda d: mirror_record(d).__setitem__(
             "absentSinceRestored", {"ops/gone_after_all.py": "restored"}),
         "a restoration that did not happen")
    case("more identical files than files is caught",
         lambda d: mirror_record(d).__setitem__("same", mirror_record(d)["files"] + 1),
         "more agreement than there are files")

    print()
    if fail:
        print(f"FAIL: {fail} case(s) failed, {ok} passed")
        return 1
    print(f"PASS: {ok} cases hold — a reviewed gap cannot quietly become an unnoticed one")
    return 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        code = self_test()
        if code:
            return code

    data = load()
    mirrors = data.get("mirrors", [])
    print("mirror parity — is anything ours only somewhere else?")
    print("-" * 58)
    print(f"  local files compared : {data.get('localFileCount')}")
    print(f"  repositories         : {len(mirrors)}")
    print()
    for mirror in mirrors:
        kind = mirror.get("kind", "?")
        print(f"  {kind:17} {mirror.get('repo')}")
        print(f"      files {mirror.get('files'):>4}  same {mirror.get('same'):>4}  "
              f"differs {len(mirror.get('differs') or []):>3}  "
              f"absent {len(mirror.get('absent') or []):>3}  "
              f"reviewed {len(mirror.get('absentReviewed') or {}):>3}")
        print(f"      {mirror.get('verdict', '')[:100]}")
    print()

    problems = check(data)
    if problems:
        print(f"FAIL: {len(problems)} problem(s)")
        for p in problems:
            print("  -", p)
        return 1

    real = [m for m in mirrors if m.get("kind") == "MIRROR"]
    others = [m for m in mirrors if m.get("kind") == "DIFFERENT PROJECT"]
    print(f"PASS: {len(real)} real mirror(s) hold nothing of ours that is absent and "
          f"unreviewed; {len(others)} other repository/repositories are not this project")
    print("NOTE: this guard made NO network request. It cannot know whether a mirror")
    print("      still exists — only that this record still says what it said.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
