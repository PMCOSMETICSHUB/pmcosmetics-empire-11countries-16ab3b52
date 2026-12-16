#!/usr/bin/env python3
"""Turn a pile of failed checks into the few actions that actually clear them.

Why this exists
---------------
A gate that reports 17 separate problems reads as 17 things to fix and
paralyses the owner. It is almost never 17 things. Most failures share a root,
and one action at a root closes every check hanging off it.

This groups the checks a run could not execute by the reason it could not
execute them, names the root of each group, and states the single action that
closes it. The number of groups is the number of real decisions, and it is
usually far smaller than the number of checks.

It also refuses to blur two things that look alike and are not:

    ENVIRONMENT  the guard exists and is correct; this runtime cannot read it.
                 Nothing about the code is wrong, and nothing is proven either.
    DEFECT       the guard ran and a property failed. This is the real work.

Calling the first a failure wastes effort on code that is fine. Calling it a
pass is the defect this whole repository exists to avoid. So each check lands in
exactly one bucket and the sentence for each is different.

Run: python ops/failure_ledger.py --self-test
     python ops/failure_ledger.py            # read config/preflight-last-run.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RUN_FILE = Path("config/preflight-last-run.json")
ROOTS_FILE = Path("config/failure-roots.json")


def load_roots() -> dict:
    """The classification rules, from the one file that owns them.

    These used to be a literal list here, and the same idea a second time inside
    unified_run.py. Two runners holding their own copy of a rule is how one fact
    gets two answers — this repository has already paid for that lesson once.
    """
    return json.loads(ROOTS_FILE.read_text(encoding="utf-8"))


RULES = load_roots()

# Matched in order; the first pattern that matches a reason decides its root.
ROOTS = RULES["roots"]


def classify(reason: str) -> dict:
    """The root for one reason string. Unmatched reasons get their own root."""
    text = (reason or "").strip()
    if not text:
        return dict(RULES["emptyReasonBecomes"])
    for root in ROOTS:
        if root["pattern"] and root["pattern"] in text:
            return root
    fallback = dict(RULES["unmatchedBecomes"])
    fallback["what"] = f"{fallback['what']}: {text}"
    return fallback


def group(checks: list[dict]) -> dict:
    """Bucket checks by root id. Returns {rootId: {"root":..., "checks": [...]}}."""
    out: dict[str, dict] = {}
    for check in checks:
        root = classify(check.get("reason", ""))
        bucket = out.setdefault(root["id"], {"root": root, "checks": []})
        bucket["checks"].append(check)
    return out


def summarise(checks: list[dict]) -> dict:
    """Counts by state, so a caller never has to recount by hand."""
    counts = {"PASS": 0, "FAIL": 0, "SKIP": 0}
    for check in checks:
        state = check.get("state", "SKIP")
        counts[state] = counts.get(state, 0) + 1
    counts["total"] = len(checks)
    return counts


def self_test() -> int:
    ok = fail = 0

    def check(name, cond, detail=""):
        nonlocal ok, fail
        if cond:
            ok += 1
            print(f"  PASS  {name}")
        else:
            fail += 1
            print(f"  FAIL  {name} {detail}")

    r = classify("not readable in this runtime; /project/ops/ holds 35 visible file(s)")
    check("a partial file view is an environment root", r["id"] == "RUNTIME_FILE_OVERLAY")
    check("an environment root is not called a defect", r["kind"] == "ENVIRONMENT")

    r = classify("this runtime could not import 'repo_scan'")
    check("a missing sibling module is its own root", r["id"] == "RUNTIME_MODULE_IMPORT")
    check("it is also an environment root", r["kind"] == "ENVIRONMENT")

    r = classify("")
    check("an empty reason is not an environment excuse", r["kind"] == "DEFECT")
    check("an empty reason is unexplained", r["id"] == "UNEXPLAINED")

    r = classify("AssertionError: cost 260 exceeds ceiling 239")
    check("a real assertion failure is a defect",
          classify("AssertionError: cost 260 exceeds ceiling 239")["kind"] == "DEFECT")

    # The rules must come from the config file, not from this module.
    check("the rules were loaded from config", RULES.get("roots") is ROOTS)
    check("every root declares its kind, action and closing condition",
          all(r.get("kind") and r.get("action") and r.get("closesWhen") for r in ROOTS))

    r = classify("something nobody has seen before")
    check("an unknown reason is never folded into a known root", r["id"] == "UNEXPLAINED")
    check("an unknown reason keeps its text", "something nobody" in r["what"])

    # Grouping must collapse many checks into few roots, without losing any.
    checks = [
        {"name": "a", "state": "SKIP", "reason": "not readable in this runtime; x"},
        {"name": "b", "state": "SKIP", "reason": "not readable in this runtime; y"},
        {"name": "c", "state": "SKIP", "reason": "could not import 'repo_scan'"},
        {"name": "d", "state": "PASS", "reason": ""},
    ]
    skipped = [c for c in checks if c["state"] != "PASS"]
    groups = group(skipped)
    check("two failing checks with one cause share one group", len(groups) == 2, list(groups))
    check("no failing check is dropped",
          sum(len(g["checks"]) for g in groups.values()) == len(skipped))
    check("the larger group is the one to fix first",
          max(groups.values(), key=lambda g: len(g["checks"]))["checks"][0]["name"] in {"a", "b"})

    counts = summarise(checks)
    check("summarise counts passes", counts["PASS"] == 1)
    check("summarise counts the rest as skip", counts["SKIP"] == 3)
    check("summarise totals", counts["total"] == 4)

    # A pass must never be grouped as something needing action.
    check("passes are not part of the failure set", all(
        c["state"] != "PASS" for g in groups.values() for c in g["checks"]))

    print(f"{ok}/{ok + fail} self-tests passed")
    return 0 if fail == 0 else 1


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()

    if not RUN_FILE.exists():
        print(f"no recorded run at {RUN_FILE}")
        print("run ops/preflight.py --record to write one, then re-run this.")
        return 2

    run = json.loads(RUN_FILE.read_text(encoding="utf-8"))
    checks = run.get("checks") or []
    if not checks:
        print(f"{RUN_FILE} records no checks")
        return 2

    counts = summarise(checks)
    print(f"recorded run: {run.get('observedAt', 'undated')}")
    print(f"checks {counts['total']}  passed {counts['PASS']}  "
          f"failed {counts['FAIL']}  unverified {counts['SKIP']}")
    print()

    actionable = [c for c in checks if c["state"] != "PASS"]
    if not actionable:
        print("every check passed. Nothing to clear.")
        return 0

    groups = group(actionable)
    ordered = sorted(groups.values(), key=lambda g: -len(g["checks"]))

    print(f"{len(actionable)} check(s) need attention, and they have "
          f"{len(ordered)} root cause(s) — not {len(actionable)}.")
    print()
    for index, bucket in enumerate(ordered, 1):
        root = bucket["root"]
        print(f"{index}. {root['id']}  [{root['kind']}]  closes {len(bucket['checks'])} check(s)")
        print(f"   what : {root['what']}")
        print(f"   do   : {root['action']}")
        print(f"   done : {root['closesWhen']}")
        print("   checks:")
        for check in bucket["checks"]:
            print(f"     - {check['name']}")
        print()

    defects = [g for g in ordered if g["root"]["kind"] == "DEFECT"]
    environment = [g for g in ordered if g["root"]["kind"] == "ENVIRONMENT"]
    print("=" * 66)
    if defects:
        print(f"REAL WORK : {sum(len(g['checks']) for g in defects)} check(s) in "
              f"{len(defects)} defect root(s). These are yours to fix.")
    else:
        print("REAL WORK : none. No guard ran and failed.")
    if environment:
        print(f"NOT OUR CODE: {sum(len(g['checks']) for g in environment)} check(s) in "
              f"{len(environment)} environment root(s). A full checkout closes them; "
              "no edit can.")
    print()
    print("an environment skip is not a pass and not a defect: it is unproven.")
    print("this tool changes nothing and opens no gate.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
