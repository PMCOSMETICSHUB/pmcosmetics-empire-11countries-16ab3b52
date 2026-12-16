#!/usr/bin/env python3
"""Check that every merged component's own tests actually run here.

The defect this exists for
--------------------------
CI step 31 was named "Verify the merged components still pass their own tests" and
ran exactly two commands:

    python3 ops/b2b/tests/test_gate.py
    python3 tests/airtable/checks/run_airtable.py

Neither file has ever been in this repository. Both branches that hold the B2B
pack hold `ops/b2b/data/` and a README and nothing else — no `src/`, no `tests/`.
`tests/airtable/checks/` does not exist on any of the nine branches. The step died
on `[Errno 2] No such file or directory` before it could verify anything, and
because it was the 31st step, steps 32 to 35 never ran.

A step that cannot execute is worse than a failing one: it burns a run and reports
nothing. But deleting the step would hide a real fact — two components this estate
depends on are NOT here.

So this guard measures the ledger instead of the missing files
--------------------------------------------------------------
`config/merge-ledger.json` already knows all of this, and says so in its own words:
`b2b-distribution-pack` is `partially-merged` with four named missing paths, and
`airtable-contract-checks` is `targets-missing` with two. The ledger's `mergeRule`
is the standard this guard enforces:

    "A component reaches the canonical repository by being copied to a named
     target path and then exercised by a check that runs in CI. A component that
     is only described is not merged. A component whose target paths do not exist
     is not merged, whatever the ledger says."

What it does, per component
---------------------------
- `merged`               → every targetPath must exist, and every test script among
                           them must run and exit 0. Anything else FAILS.
- `partially-merged`     → presentPaths must exist and missingPaths must be absent.
- `targets-missing`      → missingPaths must be absent and presentPaths must be empty.
- anything else          → skipped with its status and the ledger's own meaning.

A component the ledger declares absent is printed as a DECLARED GAP, not a pass and
not a failure. It is a fact with a name. A component whose declared-missing path has
since appeared FAILS, because a gap record that no longer describes reality is its
own lie — the same rule `config/known-missing-guards.json` lives by.

The guard fails if it exercised no test at all AND has no declared gap to show: an
empty run that prints nothing is not a clean estate.

    python3 ops/check_merged_components.py
    python3 ops/check_merged_components.py --self-test

Reads two files and, when a component is genuinely merged, runs that component's
own test script. Reads no network. Says which mechanism ran each test, because a
test executed differently from CI is not the same evidence.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEDGER = ROOT / "config" / "merge-ledger.json"

# Statuses whose rows name paths that must be present, and those that must not.
STATUS_RULES = {
    "merged": "all targetPaths present, every test among them run and passing",
    "partially-merged": "presentPaths present, missingPaths still absent",
    "targets-missing": "presentPaths empty, missingPaths still absent",
}

# A path is a test this guard should execute, as CI would.
def looks_like_test(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return (name.startswith("test_") or name.startswith("run_")) and name.endswith(".py")


def load_ledger(path: Path) -> dict:
    if not path.is_file():
        raise SystemExit(f"FAIL: {path} is missing — an unreadable ledger has "
                         "verified nothing")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise SystemExit(f"FAIL: {path} is not valid JSON: {error}")


def components(ledger: dict) -> list[dict]:
    rows = ledger.get("components")
    if not isinstance(rows, list) or not rows:
        raise SystemExit("FAIL: the ledger has no components — nothing to check")
    return [row for row in rows if isinstance(row, dict)]


def evaluate(entry: dict, exists) -> tuple[list[str], list[dict], list[dict]]:
    """(problems, tests to run, declared gaps) for one ledger row.

    `exists` is injected so the self-test can describe a tree that is not this one.
    """
    problems: list[str] = []
    to_run: list[dict] = []
    gaps: list[dict] = []

    cid = entry.get("id") or "(unnamed)"
    status = entry.get("status")
    targets = [p for p in (entry.get("targetPaths") or []) if isinstance(p, str)]
    present = [p for p in (entry.get("presentPaths") or []) if isinstance(p, str)]
    missing = [p for p in (entry.get("missingPaths") or []) if isinstance(p, str)]

    if status not in STATUS_RULES:
        return problems, to_run, gaps

    if status == "merged":
        if not targets:
            problems.append(f"{cid}: is merged but names no targetPaths, so there is "
                            "nothing to have merged")
        for path in targets:
            if not exists(path):
                problems.append(f"{cid}: is merged but {path} does not exist — a "
                                "component that is only described is not merged")
            elif looks_like_test(path):
                to_run.append({"component": cid, "path": path})
        return problems, to_run, gaps

    # partially-merged / targets-missing: the row itself declares the gap.
    for path in present:
        if not exists(path):
            problems.append(f"{cid}: declares {path} as present and it is not — the "
                            "row describes a tree that no longer exists")
    if status == "targets-missing" and present:
        problems.append(f"{cid}: is targets-missing yet declares {len(present)} "
                        "present path(s); that status means none arrived")
    if not missing:
        problems.append(f"{cid}: is {status} and names no missingPaths, so nobody can "
                        "tell what is absent")
    for path in missing:
        if exists(path):
            problems.append(f"{cid}: declares {path} as missing and it is here — "
                            "delete the stale record or set the row to merged")
        else:
            gaps.append({"component": cid, "path": path, "status": status,
                         "why": (entry.get("verifiedBy") or "").strip()})

    return problems, to_run, gaps


def run_test(path: str) -> tuple[bool, str]:
    """Run one component test the way CI does, and say if the way differed."""
    full = ROOT / path
    if not full.is_file():
        return False, "not a file"
    try:
        result = subprocess.run([sys.executable, str(full)], cwd=str(ROOT),
                                capture_output=True, text=True, timeout=300)
        tail = (result.stdout or result.stderr or "").strip().splitlines()
        return result.returncode == 0, tail[-1][:110] if tail else f"exit {result.returncode}"
    except (OSError, ValueError):
        # No processes in this runtime. Execute the file in-process instead, with
        # __name__ set to "__main__" as the interpreter would. The difference is
        # printed, because a test run another way is not the same evidence.
        import contextlib
        import io
        import runpy
        buffer = io.StringIO()
        try:
            with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
                runpy.run_path(str(full), run_name="__main__")
            ok, how = True, "in-process (no subprocess here)"
        except SystemExit as exit_:
            ok = not exit_.code
            how = f"in-process, exit {exit_.code}"
        except Exception as error:  # noqa: BLE001 - any crash is a failed test
            ok = False
            how = f"in-process crash {type(error).__name__}"
        tail = buffer.getvalue().strip().splitlines()
        return ok, f"{how}; {tail[-1][:80] if tail else ''}"


def report(ledger: dict, exists, runner) -> int:
    problems: list[str] = []
    gaps: list[dict] = []
    tests: list[dict] = []

    rows = components(ledger)
    for entry in rows:
        row_problems, row_tests, row_gaps = evaluate(entry, exists)
        problems.extend(row_problems)
        tests.extend(row_tests)
        gaps.extend(row_gaps)

    outcomes = []
    for test in tests:
        ok, detail = runner(test["path"])
        outcomes.append({**test, "ok": ok, "detail": detail})
        if not ok:
            problems.append(f"{test['component']}: its own test {test['path']} failed "
                            f"— {detail}")

    print("Merged components — does the code the ledger calls merged actually run?")
    print("-" * 72)
    by_status: dict[str, int] = {}
    for entry in rows:
        by_status[entry.get("status")] = by_status.get(entry.get("status"), 0) + 1
    print("  components : " + ", ".join(f"{n} {s}" for s, n in sorted(by_status.items())))
    print(f"  tests run  : {len(outcomes)}")
    print(f"  declared gaps: {len(gaps)}")
    print()

    for outcome in outcomes:
        mark = "PASS" if outcome["ok"] else "FAIL"
        print(f"  [{mark}] {outcome['component']}")
        print(f"         {outcome['path']} — {outcome['detail']}")

    if gaps:
        print()
        print("  DECLARED GAP — named by config/merge-ledger.json, absent from this tree.")
        print("  These are NOT passes and NOT failures: nothing was exercised.")
        for gap in gaps:
            print(f"    {gap['component']}  ->  {gap['path']}   ({gap['status']})")
        print(f"    {len(gaps)} path(s). The row's own words: "
              f"{(gaps[0]['why'] or 'no reason recorded')[:96]}")
        print("    Fix: copy each file in, then set its row to merged. Until then the")
        print("    merge is partial and the ledger already says so.")

    print()
    if problems:
        print(f"FAIL: {len(problems)} problem(s)")
        for problem in problems:
            print(f"  - {problem}")
        return 1

    if not outcomes and not gaps:
        print("FAIL: nothing was exercised and nothing is declared absent — an empty "
              "run is not a clean estate")
        return 1

    exercised = len(outcomes)
    if exercised:
        print(f"PASS: {exercised} merged component test(s) ran and passed; "
              f"{len(gaps)} path(s) are declared absent by the ledger rather than assumed")
    else:
        print("PASS: no component claims to be merged, so no component test was due; "
              f"{len(gaps)} path(s) are declared absent by the ledger rather than assumed")
        print("      This is not a green tick for a component — it is the absence of a")
        print("      merged claim to verify. A row that says merged and names a missing")
        print("      file fails above.")
    print("NOTE: this guard cannot make a component present. It can only stop the")
    print("      build from claiming a component runs when its files were never here.")
    return 0


def self_test() -> int:
    ok = fail_count = 0

    def check(name, condition, detail=""):
        nonlocal ok, fail_count
        if condition:
            ok += 1
            print(f"  PASS  {name}")
        else:
            fail_count += 1
            print(f"  FAIL  {name} {detail}")

    print("Merged components — every check must bite, and an honest gap must be spared")

    def tree(*paths):
        return lambda p: p in paths

    base = {
        "components": [
            {"id": "a", "status": "merged",
             "targetPaths": ["ops/a/code.py", "ops/a/tests/test_a.py"]},
            {"id": "b", "status": "partially-merged",
             "targetPaths": ["ops/b/x.py", "ops/b/y.py"],
             "presentPaths": ["ops/b/x.py"], "missingPaths": ["ops/b/y.py"],
             "verifiedBy": "y was never copied"},
        ]
    }

    # 1. a genuinely merged component, present, yields its test to run.
    problems, tests, gaps = evaluate(base["components"][0],
                                     tree("ops/a/code.py", "ops/a/tests/test_a.py"))
    check("a merged component with its files present is accepted", not problems)
    check("and its test script is scheduled to run",
          [t["path"] for t in tests] == ["ops/a/tests/test_a.py"])
    check("code is not mistaken for a test",
          all(looks_like_test(t["path"]) for t in tests))

    # 2. a merged component missing a file FAILS. This is the defect: a row that
    #    says merged while the file was never copied.
    problems, tests, _ = evaluate(base["components"][0], tree("ops/a/code.py"))
    check("a merged component missing its test file fails", bool(problems))
    check("and the failure names the path",
          any("ops/a/tests/test_a.py" in p for p in problems))
    check("a missing test is not scheduled anyway", tests == [])

    # 3. merged with no targetPaths at all is not a merge.
    problems, _, _ = evaluate({"id": "z", "status": "merged", "targetPaths": []}, tree())
    check("merged with no target paths fails", bool(problems))

    # 4. an honest declared gap is SPARED and reported as a gap.
    problems, tests, gaps = evaluate(base["components"][1], tree("ops/b/x.py"))
    check("an honest partial merge is not a failure", not problems)
    check("and its absent path is reported as a declared gap",
          [g["path"] for g in gaps] == ["ops/b/y.py"])
    check("the gap carries the ledger's own reason",
          gaps[0]["why"] == "y was never copied")

    # 5. a declared-missing path that has appeared is a STALE RECORD and fails.
    problems, _, gaps = evaluate(base["components"][1],
                                 tree("ops/b/x.py", "ops/b/y.py"))
    check("a gap that has since been filled fails as stale", bool(problems))
    check("and says what to do about it",
          any("set the row to merged" in p for p in problems))
    check("and no longer counts as a gap", gaps == [])

    # 6. presentPaths claiming something absent fails.
    problems, _, _ = evaluate(base["components"][1], tree("ops/b/y.py"))
    check("a present path that is not there fails", bool(problems))

    # 7. targets-missing must have an empty presentPaths and name what is absent.
    problems, _, gaps = evaluate(
        {"id": "c", "status": "targets-missing", "targetPaths": ["t/one.py", "t/two.py"],
         "presentPaths": [], "missingPaths": ["t/one.py", "t/two.py"],
         "verifiedBy": "never copied"}, tree())
    check("targets-missing with both paths absent is accepted", not problems)
    check("and both are reported as gaps", len(gaps) == 2)
    problems, _, _ = evaluate(
        {"id": "c", "status": "targets-missing", "targetPaths": ["t/one.py"],
         "presentPaths": ["t/one.py"], "missingPaths": ["t/one.py"]}, tree("t/one.py"))
    check("targets-missing claiming a present path fails", len(problems) >= 2)

    # 8. a gap row with no missingPaths tells nobody anything.
    problems, _, _ = evaluate(
        {"id": "d", "status": "partially-merged", "targetPaths": ["p.py"],
         "presentPaths": [], "missingPaths": []}, tree())
    check("a gap row with no missing paths fails", bool(problems))

    # 9. statuses this guard does not police are left alone, not silently failed.
    problems, tests, gaps = evaluate({"id": "e", "status": "superseded",
                                      "targetPaths": []}, tree())
    check("an unpoliced status raises no problem", not problems)
    check("and schedules nothing", not tests and not gaps)

    # 10. the empty-run rule, end to end through report().
    import contextlib
    import io
    empty = {"components": []}
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            code = report(empty, tree(), lambda p: (True, ""))
        raised = ""
    except SystemExit as exit_:
        code, raised = 1, str(exit_.code)
    check("a ledger with no components cannot pass", code != 0, raised[:60])

    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = report({"components": [
            {"id": "a", "status": "merged",
             "targetPaths": ["ops/a/tests/test_a.py"]}]},
            tree("ops/a/tests/test_a.py"), lambda p: (True, "3 cases"))
    output = buffer.getvalue()
    check("a merged test that passes makes the run pass", code == 0)
    check("and the output names the mechanism",
          "3 cases" in output, output[-90:])

    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = report({"components": [
            {"id": "a", "status": "merged",
             "targetPaths": ["ops/a/tests/test_a.py"]}]},
            tree("ops/a/tests/test_a.py"), lambda p: (False, "exit 1"))
    check("a merged test that fails makes the run fail", code == 1)

    # 11. the real ledger must be readable and complete enough to police.
    real = load_ledger(LEDGER)
    check("the real ledger defines statuses", bool(real.get("statuses")))
    check("every row's status is defined by the ledger",
          all(row.get("status") in (real.get("statuses") or {})
              for row in real.get("components", [])))
    check("every gap row this guard polices names a reason",
          all((row.get("verifiedBy") or "").strip()
              for row in real.get("components", [])
              if row.get("status") in ("partially-merged", "targets-missing")))

    print()
    if fail_count:
        print(f"FAIL: {fail_count} case(s) failed, {ok} passed")
        return 1
    print(f"PASS: {ok} cases hold — a merged claim needs a file, a gap needs a reason")
    return 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        code = self_test()
        if code:
            return code
    ledger = load_ledger(LEDGER)
    return report(ledger, lambda p: (ROOT / p).is_file(), run_test)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
