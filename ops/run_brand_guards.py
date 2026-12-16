#!/usr/bin/env python3
"""Run `check:brand`'s guards so a missing one is recorded, never silent.

`npm run check:brand` used to be a plain `&&` chain, so the whole step died on
the first absent file and told you nothing about the two guards behind it. Worse,
a `|| true` fix would have made real brand drift invisible. This does neither:

  * every guard check:brand names is looked for;
  * presence is decided by the repository's own git-derived file list as well as
    by the filesystem, because this runtime hands the process a truncated view: a
    file present in every branch can read as absent, and a false absence silently
    switches a guard off;
  * a guard that is present MUST run and pass — a present guard is never skipped;
  * a guard that is present but that this runtime cannot open is UNVERIFIED, never
    a pass and never a skip, and it makes the exit code 2;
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
import runpy
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GAPS = ROOT / "config" / "known-missing-guards.json"
TRACKED = ROOT / "config" / "tracked-files.txt"


def physically_readable(path: str) -> bool:
    """Can this process actually open the file? Often not, and that is not absence.

    Visibility of this tree fluctuates between calls, so a single stat is not an
    answer either: open it, a few times, with a short pause. Only a file that will
    not open on every attempt is called unreadable here.
    """
    target = ROOT / path
    for attempt in range(6):
        try:
            with open(target, "rb") as handle:
                handle.read(1)
            return True
        except FileNotFoundError:
            if attempt == 5:
                return False
            time.sleep(0.5)
        except OSError:
            return False
    return False


def repository_paths() -> set[str] | None:
    """The repository's own record of what it contains, generated from git.

    The filesystem here is a truncated overlay, so `Path.is_file()` returns False
    for files that are committed on every branch. That produced a false gap record
    for two guards that were present, and a recorded gap is skipped — so a present
    guard stopped running and the report said it was missing. A false absence is
    worse than a false presence here.

    Read from config/tracked-files.txt, and read again on each call: the overlay's
    visibility fluctuates, and a file that is real in git must look real here.

    Returns None when the list itself is unavailable, which is reported as such:
    an unreadable inventory must not read as an empty repository.
    """
    for attempt in range(6):
        try:
            text = TRACKED.read_text(encoding="utf-8")
            return {line.strip() for line in text.splitlines() if line.strip()}
        except FileNotFoundError:
            if attempt == 5:
                return None
            time.sleep(0.5)
        except OSError:
            return None
    return None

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


def run_guard(path: str, args: list[str]) -> tuple[str, str]:
    """Run one guard in this process and say what happened.

    In-process, because subprocess raises OSError [Errno 138] "emscripten does not
    support processes" here, and that used to be reported as the guard failing —
    blaming the guard for the sandbox.

    Returns (status, body) with status one of 'pass', 'fail', 'unverified'. The
    third exists so a runtime refusal cannot be dressed up as either of the other
    two: a guard that never ran has checked nothing.
    """
    saved_argv = sys.argv
    buffer = io.StringIO()
    target = str(ROOT / path)
    try:
        sys.argv = [target, *args]
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            runpy.run_path(target, run_name="__main__")
        return "pass", buffer.getvalue().strip()
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
        return ("pass" if code == 0 else "fail"), buffer.getvalue().strip()
    except (FileNotFoundError, OSError) as exc:
        # The runtime would not open the guard, or a file the guard reads. Nothing
        # was checked, and the message is kept verbatim so nobody has to guess.
        return "unverified", f"{type(exc).__name__}: {exc}"
    except Exception as exc:  # noqa: BLE001 - a crash in a guard is a failure, not a skip
        return "fail", f"{type(exc).__name__}: {exc}\n{buffer.getvalue().strip()}"
    finally:
        sys.argv = saved_argv


def main() -> int:
    gaps = load_gaps()
    inventory = repository_paths()
    ran = passed = 0
    problems: list[str] = []
    unverified: list[str] = []

    if inventory is None:
        # config/tracked-files.txt is generated from git by write_tracked_files.py.
        # Without it presence can only be guessed from a truncated filesystem, and a
        # guess here switches guards off. Regenerate rather than proceed.
        print("NOTE: config/tracked-files.txt is unavailable, so presence is decided "
              "by the filesystem alone — regenerate it with "
              "python3 ops/write_tracked_files.py")

    for path, args in GUARDS:
        in_repository = inventory is not None and path in inventory
        declared = path in gaps
        readable = physically_readable(path)

        # A declared gap must be closed by a real absence. If git says the file is
        # there, the record is a lie and every guard behind it is switched off.
        if declared and (in_repository or readable):
            where = "in config/tracked-files.txt" if in_repository else "readable here"
            problems.append(
                f"{path} is declared missing in config/known-missing-guards.json but is "
                f"present ({where}) — delete that record; a stale gap stops a guard that "
                f"exists from ever running"
            )
            continue

        if not in_repository and not readable:
            if not declared:
                problems.append(
                    f"{path} is absent and undeclared — add it, or record it in "
                    f"config/known-missing-guards.json with a reason and the fix"
                )
            else:
                record = gaps[path]
                print(f"  SKIP  {path}  — declared missing {record['declaredOn']}")
                print(f"        {record.get('whatItChecks', record['reason'])[:110]}")
            continue

        if not readable:
            # Present in the repository, not handed to this process. Not a pass, and
            # not the missing-guard case either: those are different facts.
            unverified.append(path)
            print(f"  UNVERIFIED  {path}  — in the repository, not readable in this runtime")
            continue

        ran += 1
        status, body = run_guard(path, args)
        print(f"  {status.upper():<10} {path} {' '.join(args)}".rstrip())
        if status == "pass":
            passed += 1
            tail = [line for line in body.splitlines() if line.strip()]
            if tail:
                print(f"        {tail[-1][:110]}")
        elif status == "unverified":
            unverified.append(path)
            print(f"        not run: {body[:110]}")
        else:
            problems.append(f"{path} ran and failed:\n{body[-800:]}")

    print("-" * 60)
    print(f"guards run      : {ran} ({passed} passed)")
    print(f"declared gaps   : {len(gaps)}")
    for path, record in sorted(gaps.items()):
        print(f"    {path}  ->  {record['fixedBy'][:90]}")
    if unverified:
        print(f"unverified      : {len(unverified)} — present, not readable here; "
              "a full checkout decides")

    if problems:
        print(f"\nFAIL: {len(problems)} problem(s)")
        for p in problems:
            print(f"  - {p}")
        return 1

    if unverified:
        print("\nUNVERIFIED: no guard failed, and "
              f"{len(unverified)} could not be run in this runtime. That is not a pass.")
        return 2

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

    def case(name, guards, recs, outcomes, want_rc, want_ran, inventory=None,
             readable=frozenset()):
        global GUARDS, load_gaps, run_guard, repository_paths, physically_readable
        saved = (GUARDS, load_gaps, run_guard, repository_paths, physically_readable)
        ran: list[str] = []

        def fake(path, args):
            ran.append(path)
            return outcomes.get(path, "pass"), "stub"

        GUARDS, load_gaps, run_guard = guards, (lambda: dict(recs)), fake
        repository_paths = lambda: inventory
        # Presence has two sources, and a case must control both or it is testing
        # this device's filesystem instead of the rule it claims to test.
        physically_readable = lambda path: path in readable
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                rc = main()
        finally:
            (GUARDS, load_gaps, run_guard, repository_paths,
             physically_readable) = saved
        check(name, rc == want_rc and ran == want_ran, f"rc={rc} ran={ran}")

    present = ("ops/audit_name_logo.py", [])
    absent = ("ops/check_public_links.py", [])
    record_absent = {"path": "ops/check_public_links.py", "declaredOn": "2026-12-11",
                     "reason": fake_reason, "fixedBy": "restore it"}
    record_present = dict(record_absent, path="ops/audit_name_logo.py")

    # The real defect, 2026-12-11: two guards were committed on every branch, the
    # filesystem here could not open them, records were written calling them
    # missing, and a recorded gap is SKIPPED — so present guards stopped running
    # while the report said "declared missing". Both directions are now cases.
    inventory_with_both = {"ops/sync_logo_hash.py", "ops/audit_name_logo.py",
                           "ops/check_public_links.py"}
    case("a guard git says exists is never skipped as a declared gap",
         [( "ops/check_public_links.py", [])],
         {"ops/check_public_links.py": record_absent}, {}, 1, [],
         inventory=inventory_with_both)
    case("a guard in git but unreadable here is UNVERIFIED, not skipped and not passed",
         [("ops/sync_logo_hash.py", ["--check"])], {}, {}, 2, [],
         inventory=inventory_with_both)
    case("a guard absent from git and undeclared fails",
         [("ops/sync_logo_hash.py", [])], {}, {}, 1, [], inventory=set())
    case("a guard that cannot open in this runtime is unverified, not a failure",
         [present], {}, {"ops/audit_name_logo.py": "unverified"}, 2,
         ["ops/audit_name_logo.py"], inventory=inventory_with_both,
         readable={"ops/audit_name_logo.py"})
    case("a guard whose text is unreadable is decided by git, not guessed absent",
         [("ops/sync_logo_hash.py", [])], {}, {}, 2, [],
         inventory=inventory_with_both)

    # The original cases, kept so the fix did not remove what already worked.
    case("a present, passing guard lets the build through", [present], {}, {}, 0,
         ["ops/audit_name_logo.py"], inventory=inventory_with_both,
         readable={"ops/audit_name_logo.py"})
    case("a present guard that fails fails the build", [present], {},
         {"ops/audit_name_logo.py": "fail"}, 1, ["ops/audit_name_logo.py"],
         inventory=inventory_with_both, readable={"ops/audit_name_logo.py"})
    case("a recorded absent guard is skipped, not failed", [absent],
         {"ops/check_public_links.py": record_absent}, {}, 0, [], inventory=set())
    case("an absent, undeclared guard fails the build", [absent], {}, {}, 1, [],
         inventory=set())
    case("a recorded gap that exists fails the build", [present],
         {"ops/audit_name_logo.py": record_present}, {}, 1, [],
         inventory=inventory_with_both)
    case("the two can coexist", [present, absent],
         {"ops/check_public_links.py": record_absent}, {}, 0,
         ["ops/audit_name_logo.py"], inventory={"ops/audit_name_logo.py"},
         readable={"ops/audit_name_logo.py"})

    print(f"{ok}/{ok + fail} self-tests passed")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    if "--self-test" in sys.argv[1:]:
        raise SystemExit(self_test())
    raise SystemExit(main())
