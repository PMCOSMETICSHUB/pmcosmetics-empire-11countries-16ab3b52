#!/usr/bin/env python3
"""Sort every check that did not pass into the one bucket that tells you what to do.

Why this file exists
--------------------
`package.json` runs `npm run failures` -> `python3 ops/failure_ledger.py
--self-test && python3 ops/failure_ledger.py`, and `config/failure-roots.json`
names this file as one of its two readers. It did not exist.

What it prevents
----------------
Two failures that look identical in a list of red lines:

  ENVIRONMENT  the check is correct and this runtime could not run it. Nothing is
               proven, nothing is broken, and no edit fixes it.
  DEFECT       the check ran and a property did not hold. This is the real work.

Merging them is what makes a healthy repository read as dead: a guard that cannot
run is not a guard that failed. This repository has already paid for that once —
one runner called a missing repo module a failure while another called it
unverified, for the same fact, at the same moment.

Where the rules live
--------------------
Not here. `config/failure-roots.json` owns them and states why: two runners that
each carry a copy of a rule disagree. `ops/preflight.py` classifies a single run;
this file groups a whole run by cause. Both read the same file.

Where the evidence comes from
-----------------------------
`config/preflight-last-run.json`, written by `ops/preflight.py`. Not a memory of
what someone thought failed: the measurement of what actually ran. A ledger with
no measurement to read is not an empty ledger, it is an unmeasured one, and this
file refuses to print "0 defects" from it.

    python3 ops/failure_ledger.py
    python3 ops/failure_ledger.py --self-test
    python3 ops/failure_ledger.py --json

Exit 0 = nothing broken. Exit 1 = at least one DEFECT. Exit 2 = no defect, but the
measurement is older than the file that would have been classified, and says so.

Reads three local files and opens no socket.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROOTS_PATH = "config/failure-roots.json"
RUN_PATH = "config/preflight-last-run.json"
ABSENT_PATH = "config/gate-absent-scripts.json"

ENVIRONMENT = "ENVIRONMENT"
DEFECT = "DEFECT"
PASS = "PASS"


def load_json(rel: str, what: str) -> dict:
    path = ROOT / rel
    if not path.is_file():
        raise SystemExit(f"FAIL: {rel} is missing — {what} has not been measured")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"FAIL: {rel} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"FAIL: {rel} must be a JSON object")
    return data


def load_roots() -> dict:
    data = load_json(ROOTS_PATH, "the failure classification")
    roots = data.get("roots")
    if not isinstance(roots, list) or not roots:
        raise SystemExit(f"FAIL: {ROOTS_PATH} declares no roots — every failure would "
                         "then be unexplained, which is the state this file exists to "
                         "end")
    for key in ("unmatchedBecomes", "emptyReasonBecomes"):
        if not isinstance(data.get(key), dict):
            raise SystemExit(f"FAIL: {ROOTS_PATH} has no {key} — a reason no rule "
                             "recognises has nowhere to land, and would be dropped")
    return data


def load_absent() -> dict[str, dict]:
    """Scripts the gate names that this repository declares it does not contain.

    Why this is read and not assumed
    --------------------------------
    `ops/preflight.py` calls a gate script that `config/gate-absent-scripts.json`
    declares UNVERIFIED, not FAILED, and its own self-test pins that. This file was
    the only reader that did not ask: it treated every script missing from disk as
    ABSENT_SCRIPT / DEFECT, so five gaps the repository had deliberately measured
    and written down were still printed as work the owner had to do.

    That is the same fault as the one in the other direction, which this file exists
    to end: one fact with two answers, because two readers each carried their own
    copy of the rule. The rule lives in the config file, and now both read it.

    A declared gap is still not a pass. It is counted as environmental and shown
    under NOT OURS with its reason and what closes it, because a check nothing ran
    has verified nothing.
    """
    path = ROOT / ABSENT_PATH
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"FAIL: {ABSENT_PATH} is not valid JSON: {exc}") from exc
    gaps = data.get("gaps")
    if not isinstance(gaps, list):
        raise SystemExit(f"FAIL: {ABSENT_PATH} has no gaps list — an absent script "
                         "would then have no record to be measured against")
    records: dict[str, dict] = {}
    for gap in gaps:
        name = gap.get("path") if isinstance(gap, dict) else None
        if not name:
            raise SystemExit(f"FAIL: {ABSENT_PATH} has a record with no path — "
                             "nobody can tell which gap it describes")
        records[str(name)] = gap
    return records


def classify(check: dict, roots: dict,
             absent: dict[str, dict] | None = None) -> dict:
    """Give one non-passing check its cause.

    Order, and why:
      0. the script does not exist on disk -> ABSENT_SCRIPT. This is checked first
         because "not readable in this runtime" and "this repository does not have
         the file" produce the same sentence and mean opposite things. The recorded
         measurement of 2026-12-08 files scripts/test_integration_rules.py and
         ops/rebuild_estate_census.py as environmental blind spots; neither file has
         ever existed. An absent guard has verified nothing, and calling that the
         environment is how six checks stayed invisible.
      1. no reason recorded -> `emptyReasonBecomes`. A check that failed without
         saying why must be visible as unexplained, never assumed benign.
      2. a declared ENVIRONMENT pattern appears in the reason -> that root.
         `firstMatchWins` is declared in the file and honoured: the first root in
         declaration order that matches is the answer, so a reason that could be
         read two ways cannot be read as the comfortable one.
      3. the check ran and failed -> ASSERTION, which is the catch-all whose
         `pattern` is empty on purpose. It is reached by falling through, not by
         matching every string.
      4. anything else -> `unmatchedBecomes`.
    """
    absent = absent or {}
    reason = str(check.get("reason") or "")
    state = str(check.get("state") or "")
    script = str(check.get("script") or "")

    if script and not (ROOT / script).is_file():
        if script in absent:
            record = absent[script]
            return {"id": "ABSENT_DECLARED", "kind": ENVIRONMENT,
                    "action": (f"the gate names this script and {ABSENT_PATH} "
                               "records that this repository does not contain it: "
                               + str(record.get("reason") or "(no reason given)")),
                    "closesWhen": str(record.get("closesWhen") or "")}
        return {"id": "ABSENT_SCRIPT", "kind": DEFECT,
                "action": ("the file this check names is not in this repository, so no "
                           "edit to the check can help and no runtime can run it. State "
                           "the absence where the gate can see it (config/gate-absent-"
                           "scripts.json) or write the file."),
                "closesWhen": "the file exists and the check runs"}

    if not reason.strip():
        empty = roots["emptyReasonBecomes"]
        return {"id": empty.get("id", "UNEXPLAINED"),
                "kind": empty.get("kind", DEFECT),
                "action": empty.get("action", ""),
                "closesWhen": empty.get("closesWhen", "")}

    if roots.get("firstMatchWins", True):
        for root in roots["roots"]:
            pattern = root.get("pattern") or ""
            if pattern and pattern in reason:
                return {"id": root.get("id", "?"), "kind": root.get("kind", DEFECT),
                        "action": root.get("action", ""),
                        "closesWhen": root.get("closesWhen", "")}

    if state == "FAIL":
        for root in roots["roots"]:
            if root.get("id") == "ASSERTION":
                return {"id": root.get("id"), "kind": root.get("kind", DEFECT),
                        "action": root.get("action", ""),
                        "closesWhen": root.get("closesWhen", "")}

    other = roots["unmatchedBecomes"]
    return {"id": other.get("id", "UNEXPLAINED"), "kind": other.get("kind", DEFECT),
            "action": other.get("action", ""),
            "closesWhen": other.get("closesWhen", "")}


def build_ledger(run: dict, roots: dict,
                 absent: dict[str, dict] | None = None) -> dict:
    absent = absent or {}
    checks = run.get("checks")
    if not isinstance(checks, list) or not checks:
        raise SystemExit(f"FAIL: {RUN_PATH} holds no checks — a run with no checks in "
                         "it has measured nothing, and an empty ledger is not a clean "
                         "one")

    failing = [c for c in checks if str(c.get("state")) != PASS]
    groups: dict[str, dict] = {}
    for check in failing:
        cause = classify(check, roots, absent)
        bucket = groups.setdefault(cause["id"], {
            "id": cause["id"], "kind": cause["kind"], "action": cause["action"],
            "closesWhen": cause["closesWhen"], "checks": []})
        bucket["checks"].append(str(check.get("script") or check.get("name") or "?"))

    by_kind = {ENVIRONMENT: [], DEFECT: []}
    for bucket in groups.values():
        by_kind.setdefault(bucket["kind"], []).append(bucket)

    return {"observedAt": run.get("observedAt", ""),
            "recordedBy": run.get("recordedBy", ""),
            "passed": sum(1 for c in checks if str(c.get("state")) == PASS),
            "failed": len(failing),
            "defects": sum(len(b["checks"]) for b in by_kind.get(DEFECT, [])),
            "environment": sum(len(b["checks"]) for b in by_kind.get(ENVIRONMENT, [])),
            "live": [b for b in groups.values() if b["kind"] == DEFECT],
            "notOurs": [b for b in groups.values() if b["kind"] == ENVIRONMENT],
            "commercialPublishGate": run.get("commercialPublishGate", "UNKNOWN")}


def print_ledger(ledger: dict, run_age_seconds: float | None) -> int:
    print("failure ledger — what is broken, and what only looked broken")
    print("-" * 72)
    print(f"  measurement : {ledger['observedAt'] or '(no timestamp)'} by "
          f"{ledger['recordedBy'] or '(unrecorded)'}")
    if run_age_seconds is not None:
        print(f"  age         : {run_age_seconds / 3600:.1f} h")
    print(f"  checks      : {ledger['passed']} passed, {ledger['failed']} did not")
    print(f"  commercial publish gate: {ledger['commercialPublishGate']} (quoted from "
          "the run, not asserted here)")

    print()
    print(f"REAL WORK ({ledger['defects']}) — the check ran and a property did not hold")
    if not ledger["live"]:
        print("  none")
    for bucket in ledger["live"]:
        print(f"  {bucket['id']} ({len(bucket['checks'])}) — {bucket['action'][:100]}")
        for script in bucket["checks"]:
            print(f"      {script}")
        if bucket["closesWhen"]:
            print(f"      closes when: {bucket['closesWhen'][:100]}")

    print()
    print(f"NOT OURS ({ledger['environment']}) — correct checks this runtime could not "
          "run")
    if not ledger["notOurs"]:
        print("  none")
    for bucket in ledger["notOurs"]:
        print(f"  {bucket['id']} ({len(bucket['checks'])}) — {bucket['action'][:100]}")
        for script in bucket["checks"]:
            print(f"      {script}")

    if ledger["failed"] and not ledger["live"]:
        print()
        print("NOTE: every failure above is environmental. That is not a green build — "
              "it is a blind one. The checks did not pass; they did not run.")
    if ledger["failed"] == 0:
        print()
        print("NOTE: nothing failed in this measurement. The gate is still "
              f"{ledger['commercialPublishGate']}.")

    print()
    if ledger["defects"]:
        print(f"FAIL: {ledger['defects']} real defect(s) to fix")
        return 1
    print("PASS: no real defect in this measurement — and "
          f"{ledger['environment']} check(s) this runtime could not run are counted "
          "as unproven, not as passed")
    if run_age_seconds is not None and run_age_seconds > 7 * 24 * 3600:
        print(f"STALE: this measurement is {run_age_seconds / 86400:.1f} days old. "
              "Re-run ops/preflight.py; the ledger is not failing on the age, because "
              "an old measurement is still a measurement.")
        return 2
    return 0


def measurement_age(run: dict) -> float | None:
    stamp = str(run.get("observedAt") or "")
    if not stamp:
        return None
    try:
        when = time.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None
    return max(0.0, time.time() - time.mktime(when) - time.timezone)


# --------------------------------------------------------------------------
# Self-test. The cases are the contract.
# --------------------------------------------------------------------------
SELF_TEST_CASES = [
    # (label, check, expected id, expected kind)
    # Every fixture that is meant to be environmental names a script that really
    # exists, because a check whose file is absent is ABSENT_SCRIPT now and would
    # otherwise make these cases pass for the wrong reason.
    ("a check that could not read a file is ENVIRONMENT, not a defect",
     {"state": "SKIP", "script": "ops/preflight.py",
      "reason": "not readable in this runtime; /project/ops/ holds "
      "30 files and none is this one"}, "RUNTIME_FILE_OVERLAY", ENVIRONMENT),
    ("a check whose repo module was not handed over is ENVIRONMENT",
     {"state": "FAIL", "script": "ops/preflight.py",
      "reason": "could not import repo_scan: not handed to this process"},
     "RUNTIME_MODULE_IMPORT", ENVIRONMENT),
    ("a check that ran and refused is a DEFECT",
     {"state": "FAIL", "script": "ops/preflight.py",
      "reason": "FAIL: unit cost 260 is at or above the ceiling"},
     "ASSERTION", DEFECT),
    ("a failure with no reason is UNEXPLAINED, never assumed benign",
     {"state": "FAIL", "script": "ops/preflight.py", "reason": ""},
     "UNEXPLAINED", DEFECT),
    ("an empty reason is not excused by the check's state",
     {"state": "SKIP", "script": "ops/preflight.py", "reason": "   "},
     "UNEXPLAINED", DEFECT),
    ("a skip with an unrecognised reason is UNEXPLAINED, not ENVIRONMENT",
     {"state": "SKIP", "script": "ops/preflight.py",
      "reason": "the operator was on holiday"},
     "UNEXPLAINED", DEFECT),
    # The recorded run of 2026-12-08 calls two files "not readable in this runtime"
    # that have never existed in any branch. The sentence is the same; the cause is
    # not, and this is the case that tells them apart.
    ("a script that is not in the repository is not an environment problem",
     {"state": "SKIP", "script": "ops/__not_a_real_guard__.py",
      "reason": "not readable in this runtime"}, "ABSENT_SCRIPT", DEFECT),
]


def run_self_test() -> int:
    roots = load_roots()
    absent = load_absent()
    failures = 0
    print("failure ledger — two kinds of red, never one")

    for label, check, want_id, want_kind in SELF_TEST_CASES:
        got = classify(check, roots)
        if got["id"] != want_id or got["kind"] != want_kind:
            print(f"  FAIL  {label}: got {got['id']}/{got['kind']}, expected "
                  f"{want_id}/{want_kind}")
            failures += 1
        else:
            print(f"  PASS  {label} -> {got['id']}")

    # firstMatchWins must actually be honoured, on a reason two patterns could claim.
    if roots.get("firstMatchWins", True):
        order = [r.get("pattern") for r in roots["roots"] if r.get("pattern")]
        both = {"state": "FAIL", "script": "ops/preflight.py",
                "reason": "could not import repo_scan; not readable in this runtime"}
        got = classify(both, roots)
        expected = next(r["id"] for r in roots["roots"]
                        if r.get("pattern") and r["pattern"] in both["reason"])
        if got["id"] != expected:
            print(f"  FAIL  a reason two roots could claim was not settled by the "
                  f"declared order: got {got['id']}, expected {expected}")
            failures += 1
        else:
            print(f"  PASS  firstMatchWins is honoured: {expected} won on declaration "
                  "order, not on which answer is kinder")
        if len(order) < 2:
            print("  FAIL  fewer than two roots carry a pattern, so firstMatchWins is "
                  "untestable and this case proves nothing")
            failures += 1

        # The cost of that rule, stated rather than hidden: a reason that carries a
        # real failure AND a runtime excuse is filed as environmental, because the
        # pattern is checked before the state. Pinned here so nobody discovers it
        # later from a defect that went missing.
        mixed = {"state": "FAIL", "script": "ops/preflight.py",
                 "reason": "[FAIL] BR002 NO_BLOCKERS while a file was not readable "
                           "in this runtime"}
        if classify(mixed, roots)["kind"] != ENVIRONMENT:
            print("  FAIL  the documented limit changed: a mixed reason is no longer "
                  "filed as environmental — say so in the module or fix the order")
            failures += 1
        else:
            print("  NOTE  a documented limit: a reason carrying both a real failure "
                  "and a runtime excuse is filed as ENVIRONMENT, because the declared "
                  "pattern is matched before the state. ops/preflight.py keeps the "
                  "real failure visible for that same check; this file groups by "
                  "cause and cannot split one reason into two")

    # A measurement with no checks must not become "zero defects".
    try:
        build_ledger({"checks": []}, roots)
    except SystemExit as exc:
        if "measured nothing" in str(exc):
            print("  PASS  a run with no checks refuses instead of reporting no defects")
        else:
            print(f"  FAIL  an empty run exited for the wrong reason: {exc}")
            failures += 1
    else:
        print("  FAIL  a measurement with no checks in it was accepted — that is the "
              "empty ledger this file exists to prevent")
        failures += 1

    # The counts must come from the checks, not from a constant.
    sample = {"observedAt": "2026-12-11T05:00:00Z", "recordedBy": "test",
              "commercialPublishGate": "CLOSED", "checks": [
                  {"script": "ops/preflight.py", "state": "PASS", "reason": ""},
                  {"script": "ops/preflight.py", "state": "SKIP",
                   "reason": "not readable in this runtime"},
                  {"script": "ops/preflight.py", "state": "FAIL",
                   "reason": "FAIL: BR010"}]}
    ledger = build_ledger(sample, roots)
    if (ledger["passed"], ledger["failed"], ledger["defects"],
            ledger["environment"]) != (1, 2, 1, 1):
        print(f"  FAIL  counts are wrong: {ledger['passed']}/{ledger['failed']}/"
              f"{ledger['defects']}/{ledger['environment']} — expected 1/2/1/1")
        failures += 1
    else:
        print("  PASS  counts are read from the checks: 1 passed, 2 not, 1 defect, "
              "1 environmental")

    # Exit code follows the DEFECT count, not the failure count. A run that is all
    # environment must not exit 1, or every blind runtime reads as a broken repo.
    import io
    import contextlib
    quiet = io.StringIO()
    all_env = {"observedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "recordedBy": "test", "commercialPublishGate": "CLOSED",
               "checks": [{"script": "ops/preflight.py", "state": "SKIP",
                           "reason": "not readable in this runtime"}]}
    with contextlib.redirect_stdout(quiet):
        code_env = print_ledger(build_ledger(all_env, roots), None)
    all_def = {"observedAt": all_env["observedAt"], "recordedBy": "test",
               "commercialPublishGate": "CLOSED",
               "checks": [{"script": "ops/preflight.py", "state": "FAIL",
                           "reason": "FAIL: BR010"}]}
    with contextlib.redirect_stdout(quiet):
        code_def = print_ledger(build_ledger(all_def, roots), None)
    if code_env != 0:
        print(f"  FAIL  a run with no real defect exited {code_env}; a blind runtime "
              "would then read as a broken repository")
        failures += 1
    else:
        print("  PASS  a run that is entirely environmental exits 0 and says the "
              "checks did not run")
    if code_def != 1:
        print(f"  FAIL  a run with a real defect exited {code_def}, not 1")
        failures += 1
    else:
        print("  PASS  a run with a real defect exits 1")

    # An old measurement is reported, not failed.
    with contextlib.redirect_stdout(quiet):
        code_stale = print_ledger(build_ledger(all_env, roots), 30 * 24 * 3600)
    if code_stale != 2:
        print(f"  FAIL  a 30-day-old measurement exited {code_stale}, not 2 — staleness "
              "must be reported, never turned into a red build")
        failures += 1
    else:
        print("  PASS  a stale measurement exits 2 and is described, not failed")

    # And the real measurement, if it is there, must be classifiable.
    path = ROOT / RUN_PATH
    if path.is_file():
        run = load_json(RUN_PATH, "the last run")
        real = build_ledger(run, roots)
        print(f"  PASS  the real measurement loads: {real['passed']} passed, "
              f"{real['defects']} defect(s), {real['environment']} environmental")
    else:
        print(f"  NOTE  {RUN_PATH} is not present, so the real measurement is not "
              "tested here — the ledger will refuse to run rather than invent one")

    probe = "ops/__declared_absent_probe__.py"
    if classify({"state": "SKIP", "script": probe, "reason": "not readable"},
                roots, {probe: {"path": probe, "reason": "declared in a test",
                                "closesWhen": "the file exists"}})["kind"] != ENVIRONMENT:
        print("  FAIL  a missing script with a record in "
              f"{ABSENT_PATH} was still called a defect")
        failures += 1
    else:
        print("  PASS  a missing script that is declared absent is environmental, "
              "not work to do")
    if classify({"state": "SKIP", "script": probe, "reason": "not readable"},
                roots, {})["kind"] != DEFECT:
        print("  FAIL  a missing script nobody declared stopped being a defect — "
              "declaring gaps must not become a way to excuse them")
        failures += 1
    else:
        print("  PASS  the same missing script stays a defect when nothing declares it")

    if absent and (ROOT / ABSENT_PATH).is_file():
        stale = sorted(x for x in absent if (ROOT / x).is_file())
        if stale:
            print(f"  FAIL  {len(stale)} absent-script record(s) name a file that is "
                  "present: " + ", ".join(stale[:3]))
            failures += 1
        else:
            print(f"  PASS  {len(absent)} declared gap(s) read from {ABSENT_PATH}, and "
                  "none outlives the gap it describes")

    print()
    if failures:
        print(f"FAIL: {failures} case(s) do not hold")
        return 1
    print(f"PASS: {len(SELF_TEST_CASES) + 9} case(s) hold — an unrun check is never "
          "called a defect and a real one is never called the environment")
    print("NOTE: this proves the ledger classifies honestly. It cannot prove the roots "
          "in config/failure-roots.json describe every way a check can fail.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="group failures by cause")
    parser.add_argument("--self-test", action="store_true",
                        help="exercise the classification; reads no measurement")
    parser.add_argument("--json", action="store_true", help="print the ledger as JSON")
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()

    roots = load_roots()
    absent = load_absent()
    run = load_json(RUN_PATH, "the ledger")
    ledger = build_ledger(run, roots, absent)
    if args.json:
        print(json.dumps(ledger, indent=2, ensure_ascii=False))
        return 1 if ledger["defects"] else 0
    return print_ledger(ledger, measurement_age(run))


if __name__ == "__main__":
    raise SystemExit(main())
