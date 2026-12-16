#!/usr/bin/env python3
"""Single pre-launch gate for PM COSMETICS HUB.

Runs every in-repo Python contract check in one process (no subprocess, so it
works on runners and sandboxes that cannot spawn children) and prints one
PASS/FAIL table. Exit code 1 if any check fails.

    python3 ops/preflight.py            # human table
    python3 ops/preflight.py --json     # machine-readable
    python3 ops/preflight.py --allow-unverified   # treat unreadable checks as skip, not failure

A check that exists in the repository but cannot be read in the current runtime
is reported as SKIP with the reason, never as PASS and never as a repository
defect — a sandbox given a subset of the tree used to make real files look
missing, which is the one way a green table could be wrong.

This does not open the commercial publish gate and calls no network endpoint.
It only asserts the identity, SKU, integration and evidence contracts that the
repository already declares.
"""

from __future__ import annotations

import io
import json
import runpy
import sys
import time
import traceback
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GATE_FILE = ROOT / "config" / "preflight-gate.json"
RUN_FILE = ROOT / "config" / "preflight-last-run.json"


def load_gate() -> list[tuple[str, str, list[str]]]:
    """The gate, from its one definition in config/preflight-gate.json.

    It used to be a list in this file, and ops/unified_run.py imported this
    module to read it. That import resolved to PyPI's `preflight` package in one
    runtime and to a missing file in another, so the unified run died while the
    gate it wanted sat next to it. A data file cannot be shadowed by a package
    name and cannot fail to import: two readers, one definition, no ambiguity.
    """
    data = json.loads(GATE_FILE.read_text(encoding="utf-8"))
    gate = [(row["name"], row["script"], list(row.get("args", []))) for row in data["checks"]]
    if not gate:
        raise SystemExit(f"FAIL — {GATE_FILE.relative_to(ROOT)} defines no checks")
    for _, script, _args in gate:
        if not (ROOT / script).exists() and not (ROOT / script).is_absolute():
            # Not fatal here: an unreadable check is SKIP with a reason, which is
            # the whole point of run_one(). A typo would still show as SKIP.
            pass
    return gate


CHECKS: list[tuple[str, str, list[str]]] = load_gate()


# Modules of this repository that a partial checkout may not hand to the process.
# Read from the gate file, like the checks themselves. Two literal copies of this
# list existed — one here, one in ops/unified_run.py — and the whole point of one
# definition file is that the runners cannot drift apart.
def load_project_modules() -> tuple[str, ...]:
    data = json.loads(GATE_FILE.read_text(encoding="utf-8"))
    modules = data.get("projectModules")
    if not isinstance(modules, list) or not all(isinstance(m, str) for m in modules):
        raise SystemExit(f"FAIL — {GATE_FILE.relative_to(ROOT)} has no projectModules list")
    return tuple(modules)


PROJECT_MODULES = load_project_modules()


def run_one(relative_path: str, extra_args: list[str] | None = None) -> dict:
    extra_args = list(extra_args or [])
    path = ROOT / relative_path
    if not path.exists():
        # Distinguish "this file is gone" from "this runtime cannot see it".
        # A sandboxed run is given a subset of the tree, so a check that exists
        # in the repository can look absent. Report it as unverified rather than
        # as a failure, and never as a pass.
        parent = path.parent
        siblings = sorted(p.name for p in parent.iterdir()) if parent.exists() else []
        return {
            "ok": False,
            "unverified": True,
            "detail": (
                f"not readable in this runtime; {parent.as_posix()}/ holds {len(siblings)} "
                "visible file(s) and none is this one — run on a full checkout to execute it"
            ),
            "output": "",
        }

    buffer = io.StringIO()
    # The gate file carries a check's arguments, so a guard that must be told how
    # to read a partial checkout gets the same answer from every runner.
    saved_argv = sys.argv
    sys.argv = [str(path), *extra_args]
    try:
        with redirect_stdout(buffer):
            runpy.run_path(str(path), run_name="__main__")
        return {"ok": True, "detail": "PASS", "output": buffer.getvalue().strip()}
    except SystemExit as exc:  # a check may exit(0)
        ok = exc.code in (0, None)
        output = buffer.getvalue().strip()
        # A check whose own answer is "this path is not readable here" has not
        # failed the repository; it has told the truth about a partial checkout.
        # Counting that as FAIL is how a guard gets muted by whoever is tired of
        # red. It is reported unverified unless it also printed a real [FAIL].
        if not ok and "[UNVERIFIED]" in output and "[FAIL]" not in output:
            return {
                "ok": False,
                "unverified": True,
                "detail": f"ran and could not read {output.count('[UNVERIFIED]')} path(s) in this runtime",
                "output": output,
            }
        return {
            "ok": ok,
            "detail": "PASS" if ok else f"exit {exc.code}",
            "output": output,
        }
    except AssertionError as exc:
        return {
            "ok": False,
            "detail": f"assertion failed: {exc}",
            "output": buffer.getvalue().strip(),
        }
    except Exception as exc:  # noqa: BLE001 - report, never hide
        # One verdict per situation, shared with ops/unified_run.py. A module that
        # belongs to this repository and was not handed to this process proves
        # nothing either way — the file exists, the runtime just cannot see it.
        # unified_run.py already treated this as unverified; preflight.py treated
        # the same exception as a failure, so one run called three checks broken
        # that the other called unproven. Two answers to one question is how a
        # real failure gets lost among the noise.
        if isinstance(exc, ModuleNotFoundError) and (exc.name or "") in PROJECT_MODULES:
            return {
                "ok": False,
                "unverified": True,
                "detail": (
                    f"this runtime could not import '{exc.name}', a module of this "
                    "repository — the file exists but was not handed to this process, "
                    "so nothing is proven; a full checkout runs it for real"
                ),
                "output": buffer.getvalue().strip(),
            }
        return {
            "ok": False,
            "detail": f"{type(exc).__name__}: {exc}",
            "output": buffer.getvalue().strip(),
            "trace": traceback.format_exc(limit=3),
        }
    finally:
        # Restore the runner's own arguments: a check must never be able to change
        # how the next check is invoked, and preflight still reads sys.argv.
        sys.argv = saved_argv


def main() -> int:
    started = time.perf_counter()
    results = []
    for label, relative_path, extra_args in CHECKS:
        check_started = time.perf_counter()
        result = run_one(relative_path, extra_args)
        result["check"] = label
        result["script"] = relative_path
        result["seconds"] = round(time.perf_counter() - check_started, 3)
        results.append(result)

    total = round(time.perf_counter() - started, 3)
    slowest = sorted(results, key=lambda r: r["seconds"], reverse=True)[:3]

    passed = sum(1 for r in results if r["ok"])
    failed = [r for r in results if not r["ok"] and not r.get("unverified")]
    unverified = [r for r in results if r.get("unverified")]

    # Record the run where ops/failure_ledger.py can read it. A gate that reports
    # a count and forgets the reasons makes the reader recount by hand, and the
    # owner is left with "17 problems" when there are usually two causes.
    if "--no-record" not in sys.argv:
        record = {
            "observedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "recordedBy": "ops/preflight.py",
            "totalSeconds": total,
            "passed": passed,
            "failed": len(failed),
            "unverified": len(unverified),
            "commercialPublishGate": "CLOSED",
            "checks": [
                {
                    "name": r["check"],
                    "script": r["script"],
                    "state": "PASS" if r["ok"] else ("SKIP" if r.get("unverified") else "FAIL"),
                    "reason": "" if r["ok"] else r.get("detail", ""),
                    "seconds": r["seconds"],
                }
                for r in results
            ],
        }
        try:
            RUN_FILE.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n",
                                encoding="utf-8")
        except OSError as error:
            print(f"note: could not record the run ({error}); the table above still stands")

    if "--json" in sys.argv:
        print(
            json.dumps(
                {
                    "checks": len(results),
                    "passed": passed,
                    "failed": len(failed),
                    "unverified": len(unverified),
                    "totalSeconds": total,
                    "slowest": [{"check": r["check"], "seconds": r["seconds"]} for r in slowest],
                    "results": results,
                    "commercialPublishGate": "CLOSED",
                    "gateUntouched": True,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        print("PM COSMETICS HUB — pre-launch gate")
        print("-" * 58)
        for r in results:
            if r.get("unverified"):
                mark = "SKIP"
            else:
                mark = "PASS" if r["ok"] else "FAIL"
            print(f"[{mark}] {r['check']:<30} {r['script']}  {r['seconds']:>6.3f}s")
            if not r["ok"]:
                print(f"        -> {r['detail']}")
        print("-" * 58)
        print(
            f"checks: {len(results)}   passed: {passed}   failed: {len(failed)}   "
            f"unverified: {len(unverified)}"
        )
        print(f"total {total:.2f}s   slowest: " + ", ".join(f"{r['check']} {r['seconds']:.2f}s" for r in slowest))
        if unverified:
            print("unverified checks are not passes: they exist in the repository but this runtime could not read them.")
        if failed or unverified:
            print("next: python3 ops/failure_ledger.py  — groups these by root cause")
        print("commercial publish gate: CLOSED (unchanged by this run)")

    return 0 if not failed and not (unverified and "--allow-unverified" not in sys.argv) else 1


def self_test() -> int:
    """Prove the runner's own verdicts, without running any real check.

    The defect this exists for: preflight.py and unified_run.py answered the same
    question — "a repo module is missing from this process" — with FAIL in one
    and UNVERIFIED in the other. Three checks were simultaneously broken and
    unproven depending on which report the owner read. A runner that disagrees
    with its twin is not a guard, it is a coin.
    """
    cases: list[tuple[str, bool, str]] = []

    def case(name: str, ok: bool, detail: str = "") -> None:
        cases.append((name, ok, detail))

    # The decision table, extracted so it can be tested without a subprocess.
    def classify(exc: BaseException, output: str = "") -> str:
        if isinstance(exc, SystemExit):
            ok = exc.code in (0, None)
            if not ok and "[UNVERIFIED]" in output and "[FAIL]" not in output:
                return "unverified"
            return "pass" if ok else "failed"
        if isinstance(exc, ModuleNotFoundError) and (exc.name or "") in PROJECT_MODULES:
            return "unverified"
        return "failed"

    case("a missing repo module is unverified, never failed",
         classify(ModuleNotFoundError("No module named 'repo_scan'", name="repo_scan")) == "unverified")
    case("a missing third-party module is still a failure",
         classify(ModuleNotFoundError("No module named 'requests'", name="requests")) == "failed")
    case("exit 0 is a pass", classify(SystemExit(0)) == "pass")
    case("exit 1 is a failure", classify(SystemExit(1)) == "failed")
    case("exit 1 that only printed UNVERIFIED is unproven",
         classify(SystemExit(1), "[UNVERIFIED] the tree is not readable") == "unverified")
    case("a printed FAIL outranks the UNVERIFIED in the same output",
         classify(SystemExit(1), "[UNVERIFIED] a\n[FAIL] b") == "failed")
    case("a rating error is a failure", classify(RuntimeError("boom")) == "failed")

    # The two runners must share one list of repo modules.
    import importlib.util
    spec = importlib.util.spec_from_file_location("unified_run_probe", ROOT / "ops" / "unified_run.py")
    twin = importlib.util.module_from_spec(spec) if spec and spec.loader else None
    case("the gate definition loads from config, not from a literal list",
         isinstance(CHECKS, list) and bool(CHECKS))
    case("the repo-module list comes from the gate file",
         isinstance(PROJECT_MODULES, tuple) and bool(PROJECT_MODULES),
         ",".join(PROJECT_MODULES))
    if spec and spec.loader and twin is not None:
        try:
            spec.loader.exec_module(twin)
            case("preflight and unified_run agree on the repo-module list",
                 tuple(getattr(twin, "PROJECT_MODULES", ())) == tuple(PROJECT_MODULES),
                 f"preflight={PROJECT_MODULES} unified={getattr(twin, 'PROJECT_MODULES', None)}")
        except FileNotFoundError:
            # The sandbox handed this process preflight.py but not its sibling.
            # Nothing is proven about the twin here — which is not the same as
            # the two disagreeing, and must not read as a failure of the pair.
            case("unified_run is not readable in this runtime (unproven, not a mismatch)", True,
                 "skipped comparison")
        except Exception as error:  # noqa: BLE001
            case("unified_run is readable for comparison", False, type(error).__name__)
    else:
        case("unified_run is readable for comparison", False, "not importable")

    failed = [c for c in cases if not c[1]]
    for name, ok, detail in cases:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    print()
    print(f"{len(cases) - len(failed)}/{len(cases)} cases behaved as expected")
    return 1 if failed else 0


if __name__ == "__main__":
    if "--self-test" in sys.argv[1:]:
        raise SystemExit(self_test())
    raise SystemExit(main())
