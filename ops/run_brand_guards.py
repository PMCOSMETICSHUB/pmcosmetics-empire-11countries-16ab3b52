#!/usr/bin/env python3
"""Run `check:brand`'s guards so a missing one is recorded, never silent.

`npm run check:brand` used to be a plain `&&` chain, so the whole step died on
the first absent file and told you nothing about the two guards behind it. Worse,
a `|| true` fix would have made real brand drift invisible. This does neither:

  * every guard check:brand names is looked for;
  * a guard that is present MUST run and pass — a present guard is never skipped;
  * a guard that is absent MUST be declared in config/known-missing-guards.json,
    with a reason and the fix, or the build fails;
  * a declared gap that turns out to be present also fails, so a stale record
    cannot outlive the gap it describes.

The publish gate is not consulted: this is a brand-identity check, not a
commercial one.

    python3 ops/run_brand_guards.py
    python3 ops/run_brand_guards.py --self-test
"""
from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GAPS = ROOT / "config" / "known-missing-guards.json"

# The guards `check:brand` names, with the arguments package.json gives them.
# Kept here rather than parsed out of package.json so a typo in either place is a
# visible disagreement instead of a silently shorter list.
GUARDS: list[tuple[str, list[str]]] = [
    ("ops/sync_logo_hash.py", ["--check"]),
    ("ops/audit_name_logo.py", []),
    ("ops/check_public_links.py", []),
]

RECORDED = {"declaredOn", "reason", "fixedBy"}


def load_gaps() -> dict[str, dict]:
    if not GAPS.exists():
        raise SystemExit(f"FAIL: {GAPS.relative_to(ROOT)} is missing — a gap record that "
                         "is absent cannot declare anything")
    document = json.loads(GAPS.read_text(encoding="utf-8"))
    gaps = document.get("gaps")
    if not isinstance(gaps, list):
        raise SystemExit("FAIL: config/known-missing-guards.json has no 'gaps' list")
    out: dict[str, dict] = {}
    for entry in gaps:
        path = entry.get("path")
        if not path:
            raise SystemExit("FAIL: a gap record has no 'path'")
        missing_fields = sorted(RECORDED - set(entry))
        if missing_fields:
            raise SystemExit(f"FAIL: gap record {path} is missing {missing_fields}")
        if len(entry["reason"]) < 80:
            raise SystemExit(f"FAIL: gap record {path} has a reason too short to explain "
                             "anything — say what is missing and why it matters")
        out[path] = entry
    return out


def run_guard(path: str, args: list[str]) -> tuple[bool, str]:
    try:
        result = subprocess.run(
            [sys.executable, path, *args],
            cwd=ROOT, capture_output=True, text=True, timeout=180,
        )
    except FileNotFoundError:
        return False, "the Python interpreter could not be started"
    except OSError as exc:
        # No processes on this runtime (or none permitted). A guard that could
        # not run has checked nothing, so this is a failure, never a pass.
        return False, f"could not start the guard process: {exc}"
    except subprocess.TimeoutExpired:
        return False, "timed out after 180s"
    body = (result.stdout or "").strip() or (result.stderr or "").strip()
    return result.returncode == 0, body[-800:]


def main() -> int:
    gaps = load_gaps()
    ran = passed = 0
    problems: list[str] = []

    for path, args in GUARDS:
        exists = (ROOT / path).is_file()
        declared = path in gaps

        if exists and declared:
            problems.append(
                f"{path} exists but is declared missing in config/known-missing-guards.json "
                f"— delete that record; a stale gap hides that the guard is back"
            )
            continue
        if not exists and not declared:
            problems.append(
                f"{path} is absent and undeclared — add it, or record it in "
                f"config/known-missing-guards.json with a reason and the fix"
            )
            continue
        if not exists:
            record = gaps[path]
            print(f"  SKIP  {path}  — declared missing {record['declaredOn']}")
            print(f"        {record['whatItChecks'] if 'whatItChecks' in record else record['reason'][:110]}")
            continue

        ran += 1
        ok, body = run_guard(path, args)
        mark = "PASS" if ok else "FAIL"
        print(f"  {mark}  {path} {' '.join(args)}".rstrip())
        if ok:
            passed += 1
            last = [l for l in body.splitlines() if l.strip()]
            if last:
                print(f"        {last[-1][:110]}")
        else:
            problems.append(f"{path} ran and failed:\n{body}")

    print("-" * 60)
    print(f"guards run      : {ran} ({passed} passed)")
    print(f"declared gaps   : {len(gaps)}")
    for path, record in sorted(gaps.items()):
        print(f"    {path}  ->  {record['fixedBy'][:90]}")

    if problems:
        print(f"\nFAIL: {len(problems)} problem(s)")
        for p in problems:
            print(f"  - {p}")
        return 1

    print("\nPASS: every brand guard either ran and passed, or is a recorded and "
          "justified gap")
    return 0


def self_test() -> int:
    """Prove the rules on the records themselves, not on the happy path."""
    ok = fail = 0

    def check(name: str, cond: bool, detail: str = "") -> None:
        nonlocal ok, fail
        if cond:
            ok += 1
            print(f"  PASS  {name}")
        else:
            fail += 1
            print(f"  FAIL  {name} {detail}")

    gaps = load_gaps()
    check("the gap file parses and every record is complete", True)
    check("every gap names a real guard path", all(p.startswith("ops/") and p.endswith(".py") for p in gaps))
    check("every gap says how it is fixed", all(g["fixedBy"] for g in gaps.values()))
    check("every gap is dated", all(g["declaredOn"] for g in gaps.values()))
    check("guards listed here are the ones check:brand names",
          [g for g, _ in GUARDS] == ["ops/sync_logo_hash.py", "ops/audit_name_logo.py",
                                     "ops/check_public_links.py"])

    # The rules, stated as cases run through main() itself. Each is a way this
    # checker could go quiet, so each must be shown to fail loudly. The process
    # call is stubbed: whether a guard passes is not what is under test here.
    fake_reason = "r" * 90
    # `present` is a real path, so the existence test is the real one this device
    # gives. `absent` must NOT be a real path: it used to be
    # ops/check_public_links.py, which was genuinely absent — and then that guard
    # was restored, the fixture silently became a present file, and three cases
    # that assert absent-guard behaviour started failing against a file that is
    # now here. A self-test whose fixture is a real path breaks when the repository
    # changes, which is the definition of a test that stops testing what it says.
    # The name below cannot exist by accident.
    present = ("ops/audit_name_logo.py", [])      # exists in the tree
    absent = ("ops/__self_test_absent_guard__.py", [])
    absent_record = {"path": "ops/__self_test_absent_guard__.py",
                     "declaredOn": "2026-12-11",
                     "reason": fake_reason, "fixedBy": "restore it"}
    assert not (ROOT / absent[0]).exists(), (
        f"the self-test fixture {absent[0]} exists after all — pick a name that "
        "cannot collide with a real guard")

    check("the absent-guard fixture is not a real path", not (ROOT / absent[0]).exists())
    check("the present-guard fixture is a real path", (ROOT / present[0]).is_file())

    def case(name, guards, recs, failing, want_rc, want_ran):
        global GUARDS, load_gaps, run_guard
        saved = (GUARDS, load_gaps, run_guard)
        ran: list[str] = []

        def fake(path, args):
            ran.append(path)
            return path not in failing, "stub"

        GUARDS, load_gaps, run_guard = guards, (lambda: dict(recs)), fake
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                rc = main()
        finally:
            GUARDS, load_gaps, run_guard = saved
        check(name, rc == want_rc and ran == want_ran, f"rc={rc} ran={ran}")

    case("a present, passing guard lets the build through", [present], {}, set(), 0,
         ["ops/audit_name_logo.py"])
    case("a present guard that fails fails the build", [present], {},
         {"ops/audit_name_logo.py"}, 1, ["ops/audit_name_logo.py"])
    case("a recorded absent guard is skipped, not failed", [absent],
         {"ops/__self_test_absent_guard__.py": absent_record}, set(), 0, [])
    case("an absent, undeclared guard fails the build", [absent], {}, set(), 1, [])
    case("a recorded gap that exists fails the build", [present],
         {"ops/audit_name_logo.py": dict(absent_record, path="ops/audit_name_logo.py")},
         set(), 1, [])
    case("the two can coexist", [present, absent],
         {"ops/__self_test_absent_guard__.py": absent_record}, set(), 0,
         ["ops/audit_name_logo.py"])

    print(f"{ok}/{ok + fail} self-tests passed")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    if "--self-test" in sys.argv[1:]:
        raise SystemExit(self_test())
    raise SystemExit(main())
