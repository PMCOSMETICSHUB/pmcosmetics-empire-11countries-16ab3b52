#!/usr/bin/env python3
"""The pre-launch gate, run once, in one process, with one verdict.

Why this file exists
--------------------
`package.json` has run `python3 ops/preflight.py` from the `preflight` and
`test:preflight` scripts, `verify` chains it, `ops/test_wiring.py` asserts it is
chained, and `config/preflight-gate.json` names it as the runner of the gate.
None of it existed. `npm run test:preflight` died on [Errno 2] in CI step 33, and
because the step is `test:all && test:preflight && all:fast`, the two runners
after it never started either. A whole rung of the ladder was reported as
missing work rather than as a missing file.

What it does
------------
Reads `config/preflight-gate.json` — the one definition of the gate, in JSON so
that the runner and any other reader cannot disagree about which checks exist —
and runs every check in it in this process, in the declared order.

Three outcomes, never two:

  PASS         the check ran and a property held.
  UNVERIFIED   the check exists and is correct, but this runtime could not run
               it: its file is not in the checkout, or a module of this
               repository was not handed to the process. Nothing is proven and
               nothing is broken. `ops/unified_run.py` sees the same list.
  FAILED       the check ran and a property did not hold, or its file is absent
               and nothing declares it absent.

A check that prints `[UNVERIFIED]` and exits 0 is UNVERIFIED, not PASS. A check
that prints `[FAIL]` anywhere is FAILED even when it also printed a skip, because
the real failure must win over the excuse. This is the rule that stops a green
report from lying, and it is the rule the `--self-test` below exercises.

Exit codes, the contract `package.json` and CI already rely on:

  0  every check passed
  1  something is broken
  2  nothing is broken, but something could not be verified here

A gate check whose script is absent from this repository cannot pass and cannot
be quietly dropped. It is UNVERIFIED only when `config/gate-absent-scripts.json`
declares it, with a reason and what closes it; an undeclared absence is FAILED,
because an absent guard has never checked anything and saying nothing about it is
how the last four rungs were lost.

    python3 ops/preflight.py
    python3 ops/preflight.py --allow-unverified   # exit 2 becomes 0, and says so
    python3 ops/preflight.py --self-test

Reads the repository's own files and runs the checks it declares. Writes
`config/preflight-last-run.json`; with --self-test it writes nothing at all.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import re
import runpy
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GATE_PATH = "config/preflight-gate.json"
ROOTS_PATH = "config/failure-roots.json"
ABSENT_PATH = "config/gate-absent-scripts.json"
LAST_RUN_PATH = "config/preflight-last-run.json"

PASS = "PASS"
UNVERIFIED = "SKIP"
FAILED = "FAIL"
# The on-disk names stay PASS/SKIP/FAIL because config/preflight-last-run.json
# already uses them and a reader written against the old file must keep working.

VERDICT_EXIT = {PASS: 0, FAILED: 1, UNVERIFIED: 2}

_MISSING_MODULE = re.compile(r"No module named '([^']+)'")


def load_json(rel: str, what: str) -> dict:
    path = ROOT / rel
    if not path.is_file():
        raise SystemExit(f"FAIL: {rel} is missing — {what} cannot run without it")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"FAIL: {rel} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"FAIL: {rel} must be a JSON object")
    return data


def load_project_modules(gate: dict) -> set[str]:
    """Modules of this repository that a partial checkout may not hand over.

    Read from the gate file rather than written here: the same list in two
    runners is how one of them called a missing module a failure while the other
    called it unverified, for the same fact, in the same second.
    """
    modules = gate.get("projectModules")
    if not isinstance(modules, list) or not modules:
        raise SystemExit("FAIL: config/preflight-gate.json has no projectModules — a "
                         "runner that cannot tell a missing repo module from a broken "
                         "check will call one of them the wrong thing")
    return {str(m) for m in modules}


def load_roots() -> list[dict]:
    data = load_json(ROOTS_PATH, "the failure classifier")
    roots = data.get("roots")
    if not isinstance(roots, list) or not roots:
        raise SystemExit(f"FAIL: {ROOTS_PATH} declares no failure roots")
    return roots


def classify(code: int, output: str, *, project_modules: set[str],
             roots: list[dict], missing_script: bool = False,
             declared_absent: bool = False) -> tuple[str, str]:
    """Turn an exit code and its output into one of three states, with a reason.

    Pure on purpose: this is the only place a result is interpreted, so the
    --self-test can drive it without running a check, and `ops/unified_run.py`
    calls this same function instead of keeping a second copy of these rules.
    """
    text = output or ""
    if missing_script:
        if declared_absent:
            return UNVERIFIED, (f"the script is not in this repository; it is declared "
                                f"absent in {ABSENT_PATH} with a reason and what closes it")
        return FAILED, ("the script this gate check names does not exist — no edit to "
                        "the check can help, and silence about it has verified nothing")

    missing = _MISSING_MODULE.search(text)
    if missing and code != 0:
        name = missing.group(1)
        if name in project_modules:
            return UNVERIFIED, (f"could not import {name}: a module of this repository "
                                "was not handed to this process")
        return FAILED, f"could not import {name}: that is not a module of this repository"

    has_fail = "[FAIL]" in text or re.search(r"^FAIL\b", text, re.M) is not None
    has_skip = "[UNVERIFIED]" in text or "[SKIP]" in text

    if code == 0:
        if has_skip:
            return UNVERIFIED, "the check exited 0 but reported it could not verify"
        return PASS, ""

    if has_fail:
        return FAILED, _first_failure(text)
    if has_skip:
        return UNVERIFIED, "the check could not run here and said so"

    for root in roots:
        pattern = root.get("pattern") or ""
        if pattern and pattern in text:
            if root.get("kind") == "ENVIRONMENT":
                return UNVERIFIED, f"{root['id']}: {root.get('what', '')}".strip()
    return FAILED, _first_failure(text) or f"exited {code} with no reason recorded"


def _first_failure(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if re.match(r"^FAIL\b", stripped) or "[FAIL]" in stripped:
            return stripped[:300]
    return ""


def declared_absent() -> set[str]:
    """Gate scripts this repository knows it does not have.

    Optional file `config/gate-absent-scripts.json`. Every record carries a
    reason and what closes it, for the same purpose `known-missing-guards.json`
    serves `check:brand`: absence must be stated or it must break the build.
    """
    path = ROOT / ABSENT_PATH
    if not path.is_file():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return set()
    return {g.get("path") for g in data.get("gaps", []) if g.get("path")}


def run_check(script: str, args: list[str], project_modules: set[str],
              roots: list[dict], absent: set[str]) -> tuple[str, str, float]:
    """Run one gate check in this process and classify it."""
    path = ROOT / script
    started = time.time()
    if not path.is_file():
        state, reason = classify(1, "", project_modules=project_modules, roots=roots,
                                 missing_script=True,
                                 declared_absent=script in absent)
        return state, reason, time.time() - started

    buffer = io.StringIO()
    code = 0
    old_argv = sys.argv
    sys.argv = [str(path), *args]
    try:
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            try:
                runpy.run_path(str(path), run_name="__main__")
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
            except BaseException as exc:  # noqa: BLE001 - a check that explodes is a result
                code = 1
                buffer.write(f"\n[FAIL] {type(exc).__name__}: {exc}\n")
                buffer.write(traceback.format_exc())
    finally:
        sys.argv = old_argv
    state, reason = classify(code, buffer.getvalue(),
                             project_modules=project_modules, roots=roots)
    return state, reason, time.time() - started


def commercial_gate() -> str:
    """Whether any product is publishable, read from the records, not asserted."""
    records = sorted((ROOT / "evidence").glob("*/evidence-record.yaml"))
    if not records:
        return "CLOSED"
    try:
        import yaml
    except ImportError:
        return "UNKNOWN"
    for record in records:
        try:
            data = yaml.safe_load(record.read_text(encoding="utf-8")) or {}
        except Exception:  # noqa: BLE001
            continue
        decision = data.get("gate_decision") or {}
        if decision.get("publishable") is True:
            return "OPEN"
    return "CLOSED"


def run_gate(gate: dict, *, verbose: bool = True) -> dict:
    """Run every declared check in order and return the report."""
    modules = load_project_modules(gate)
    roots = load_roots()
    absent = declared_absent()

    checks = gate.get("checks")
    if not isinstance(checks, list) or not checks:
        raise SystemExit("FAIL: config/preflight-gate.json declares no checks — an "
                         "empty gate has verified nothing")

    results = []
    started = time.time()
    for entry in checks:
        script = entry.get("script")
        if not script:
            raise SystemExit("FAIL: a gate check has no script — a check nothing can "
                             "run is not a check")
        state, reason, seconds = run_check(script, list(entry.get("args") or []),
                                           modules, roots, absent)
        results.append({"name": entry.get("name", script), "script": script,
                        "state": state, "reason": reason,
                        "seconds": round(seconds, 3)})
        if verbose:
            mark = {PASS: "PASS", FAILED: "FAIL", UNVERIFIED: "SKIP"}[state]
            print(f"  {mark:<5} {entry.get('name', script)[:52]:<54} {seconds:5.2f}s"
                  + (f"  {reason[:60]}" if reason else ""))

    passed = sum(1 for r in results if r["state"] == PASS)
    failed = sum(1 for r in results if r["state"] == FAILED)
    unverified = sum(1 for r in results if r["state"] == UNVERIFIED)
    return {"observedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "recordedBy": "ops/preflight.py",
            "totalSeconds": round(time.time() - started, 3),
            "passed": passed, "failed": failed, "unverified": unverified,
            "commercialPublishGate": commercial_gate(),
            "checks": results}


def summarise(report: dict) -> int:
    print()
    print(f"preflight: {len(report['checks'])} checks · {report['passed']} PASS · "
          f"{report['failed']} FAIL · {report['unverified']} SKIP · "
          f"{report['totalSeconds']}s")
    print(f"commercial publish gate: {report['commercialPublishGate']} (read from "
          "evidence/*/evidence-record.yaml, not asserted here)")

    failed = [r for r in report["checks"] if r["state"] == FAILED]
    unverified = [r for r in report["checks"] if r["state"] == UNVERIFIED]
    for r in failed:
        print(f"  [FAIL] {r['script']}: {r['reason'][:200]}")
    for r in unverified:
        print(f"  [UNVERIFIED] {r['script']}: {r['reason'][:200]}")

    if failed:
        print(f"FAIL: {len(failed)} gate check(s) broken")
        return 1
    if unverified:
        print(f"UNVERIFIED: nothing is broken, and {len(unverified)} check(s) could not "
              "run here. A green gate needs them run on a full checkout.")
        return 2
    print("PASS: every gate check ran and held")
    return 0


# --------------------------------------------------------------------------
# Self-test. The cases are the contract: if one of these stops holding, the
# runner has started telling a reader something that is not true.
# --------------------------------------------------------------------------
SELF_TEST_CASES = [
    ("a check that ran and held is PASS", 0, "PASS: all good\n", PASS, {}),
    ("a check that printed [UNVERIFIED] and exited 0 is not a PASS", 0,
     "[UNVERIFIED] 6 paths not readable\n", UNVERIFIED, {}),
    ("a check that failed is FAILED", 1, "FAIL: cost above ceiling\n", FAILED, {}),
    ("a skip and a failure together are FAILED, the real one wins", 1,
     "[UNVERIFIED] path missing\n[FAIL] BR010 cost above ceiling\n", FAILED, {}),
    ("a bare FAIL: line is FAILED", 1, "FAIL: 3 records do not validate\n", FAILED, {}),
    ("a guard that prints 'FAIL docs/x at line 12' is FAILED too", 1,
     "FAIL docs/ESTATE-REPORT-AR.md no longer matches the config files "
     "(first difference at line 12)\n     regenerate: python3 ops/build_estate_report_ar.py\n",
     FAILED, {}),
    ("exit 1 with only [UNVERIFIED] is UNVERIFIED", 1,
     "[UNVERIFIED] module not handed over\n", UNVERIFIED, {}),
    ("a missing repo module is UNVERIFIED, not a broken check", 1,
     "ModuleNotFoundError: No module named 'repo_scan'\n", UNVERIFIED, {}),
    ("a missing third-party module is FAILED", 1,
     "ModuleNotFoundError: No module named 'requests'\n", FAILED, {}),
    ("an absent script nobody declared is FAILED", 1, "", FAILED,
     {"missing_script": True}),
    ("an absent script that is declared is UNVERIFIED", 1, "", UNVERIFIED,
     {"missing_script": True, "declared_absent": True}),
    ("exit 1 with no reason at all is FAILED, never a pass", 1, "", FAILED, {}),
]


def run_self_test() -> int:
    modules = {"repo_scan"}
    roots = load_roots()
    failures = 0
    print("preflight verdict logic — a green report must not be able to lie")
    for label, code, output, expected, extra in SELF_TEST_CASES:
        state, _reason = classify(code, output, project_modules=modules,
                                  roots=roots, **extra)
        if state != expected:
            print(f"  FAIL  {label}: got {state}, expected {expected}")
            failures += 1
        else:
            print(f"  PASS  {label}")

    for state, expected in ((PASS, 0), (FAILED, 1), (UNVERIFIED, 2)):
        if VERDICT_EXIT[state] != expected:
            print(f"  FAIL  {state} must exit {expected}, the contract says it exits "
                  f"{VERDICT_EXIT[state]}")
            failures += 1
    print("  PASS  exit codes 0 / 1 / 2 mean pass / broken / unverified, as declared")

    gate = load_json(GATE_PATH, "the gate")
    from_gate = load_project_modules(gate)
    if not from_gate:
        print("  FAIL  projectModules is empty, so every missing module would be FAILED")
        failures += 1
    else:
        print(f"  PASS  projectModules is read from the gate file ({len(from_gate)} "
              "module(s)), not written into this runner")

    try:
        run_gate({"checks": [], "projectModules": ["repo_scan"]}, verbose=False)
    except SystemExit as exc:
        if "no checks" in str(exc):
            print("  PASS  an empty gate refuses instead of reporting nothing broken")
        else:
            print(f"  FAIL  an empty gate exited for the wrong reason: {exc}")
            failures += 1
    else:
        print("  FAIL  an empty gate reported success — an empty gate has verified "
              "nothing")
        failures += 1

    absent = declared_absent()
    missing = sorted({c["script"] for c in gate["checks"]
                      if not (ROOT / c["script"]).is_file()})
    undeclared = [s for s in missing if s not in absent]
    if undeclared:
        print(f"  FAIL  {len(undeclared)} gate check(s) name a script that does not "
              f"exist and nothing declares it: {undeclared[:4]}")
        failures += 1
    else:
        print(f"  PASS  {len(missing)} gate script(s) absent from this repository, all "
              "declared with a reason")

    stale = sorted(s for s in absent if (ROOT / s).is_file())
    if stale:
        print(f"  FAIL  {len(stale)} absent-script record(s) describe a file that is "
              f"present: {stale[:4]} — a stale gap record is its own lie")
        failures += 1
    else:
        print("  PASS  no absent-script record outlives the gap it describes")

    print()
    if failures:
        print(f"FAIL: {failures} case(s) do not hold")
        return 1
    print(f"PASS: {len(SELF_TEST_CASES) + 5} case(s) hold — a check that did not run is "
          "never reported as one that passed")
    print("NOTE: this proves the runner reads results honestly. It cannot prove a check "
          "it ran was the right check.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="run the pre-launch gate")
    parser.add_argument("--self-test", action="store_true",
                        help="exercise the verdict logic; runs no check")
    parser.add_argument("--allow-unverified", action="store_true",
                        help="treat 'nothing broken, something unverified' as success, "
                             "while still printing what was not verified")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--no-record", action="store_true",
                        help="do not write config/preflight-last-run.json")
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()

    gate = load_json(GATE_PATH, "the gate")
    print(f"pre-launch gate — {len(gate['checks'])} checks from {GATE_PATH}, one process")
    print("-" * 74)
    report = run_gate(gate, verbose=not args.json)

    if not args.no_record:
        try:
            (ROOT / LAST_RUN_PATH).write_text(
                json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        except OSError as exc:
            print(f"NOTE: could not write {LAST_RUN_PATH}: {exc}")

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        if report["failed"]:
            code = VERDICT_EXIT[FAILED]
        elif report["unverified"]:
            code = VERDICT_EXIT[UNVERIFIED]
        else:
            code = VERDICT_EXIT[PASS]
    else:
        code = summarise(report)

    if code == 2 and args.allow_unverified:
        print("NOTE: --allow-unverified is in effect: this run exits 0 while the items "
              "above are still unverified. Nothing above became a pass.")
        return 0
    return code


if __name__ == "__main__":
    raise SystemExit(main())
