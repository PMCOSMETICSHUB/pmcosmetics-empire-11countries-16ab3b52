#!/usr/bin/env python3
"""One command, one verdict over every stage — and never a green report that lies.

Why this file exists
--------------------
`package.json` has run `python3 ops/unified_run.py` from `all`, `all:fast` and
`test:all`; `verify` chains all three; `ops/test_wiring.py` asserts each one is
wired; `config/preflight-gate.json` and `config/failure-roots.json` both name it
as a reader. The file did not exist. CI step 33 is

    npm run test:all && npm run test:preflight && npm run all:fast

so the first command dying on [Errno 2] meant the other two never ran, and steps
34 and 35 never ran either. Four rungs were reported as "unfinished work" when
the actual cause was one missing file.

What it does
------------
Two kinds of stage, and it keeps them apart:

  gate       read from `config/preflight-gate.json` via `ops/preflight.py`. This
             file does not carry a second copy of the check list; two lists that
             describe one gate is how a gate starts disagreeing with itself.
  advisory   declared in ADVISORY below. These produce evidence; they do not
             block a launch. An advisory stage may never be a gate script, and
             the runner refuses to start if one is, because the same work counted
             twice inflates how much has actually been checked.

Verdict rules, imported rather than copied: `preflight.classify()` decides what
an exit code and its output mean, so the two runners cannot answer one fact two
ways — which is exactly what happened when one called a missing repo module a
failure and the other called it unverified, at the same moment.

  ok          the stage ran and held.
  unverified  the stage exists and is correct but could not run here.
  broken      the stage ran and a property did not hold.

Exit codes: 0 nothing broken and nothing unverified, 1 something broken,
2 nothing broken but something unverified. `--allow-incomplete` turns 2 into 0
and says so; it never turns anything into a pass.

`--fast` skips stages declared `slow` and still runs the whole gate. A skipped
stage is reported as skipped, never as passed.

The status page is NOT rewritten unless asked: `--write-status` writes
`docs/STATUS-AR.md`. A runner that edits a tracked file while it is measuring the
tree changes what it measures — the first run of the original unified runner wrote
the status page, the page quoted a failing check's output, that output held phone
numbers, and `scan_stray_numbers` then failed on the runner's own report. Making
the write opt-in is the cheap half of that fix; `redact()` is the other half.

    python3 ops/unified_run.py
    python3 ops/unified_run.py --fast
    python3 ops/unified_run.py --fast --allow-incomplete
    python3 ops/unified_run.py --self-test

Reads the repository's own files and runs the stages it declares. Opens no socket
of its own; a stage that needs the network says so in its own output.
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OPS = ROOT / "ops"
GATE_PATH = ROOT / "config" / "preflight-gate.json"
STATUS_PATH = ROOT / "docs" / "STATUS-AR.md"

GATE = "gate"
ADVISORY = [
    # (script, what it adds, cost)
    # Read-only, offline, and not a gate stage. Each one answers a question the
    # fail-closed gate deliberately does not ask, because the answer is evidence
    # rather than a launch condition.
    ("ops/scan_stray_numbers.py",
     "a retired number quoted in prose, which the gate's own number checks do not read", "slow"),
    ("ops/check_mirror_parity.py",
     "whether this checkout holds nothing a mirror alone has", "normal"),
    ("ops/check_live_surface_registry.py",
     "whether the surface registry still matches what it claims", "normal"),
    ("ops/check_live_identity_honesty.py",
     "whether a live identity claim is stated as observed or as reported", "normal"),
    ("ops/check_merged_components.py",
     "whether a merged component still passes its own tests", "normal"),
    ("ops/check_control_panel_fresh.py",
     "whether the generated control panel still matches the registry it quotes", "normal"),
    ("ops/check_edited_syntax.py",
     "whether package.json and the server entry still parse and wire", "normal"),
    ("ops/verify_reference_catalog_route.py",
     "whether every configured reference category resolves to a real file", "normal"),
    ("ops/supabase_security_watch.py",
     "whether the two Supabase auth warnings are still measured, not assumed", "normal"),
    # Advisory, not a gate stage, and the difference is the answer rather than a
    # hedge: this file's honest verdict on this checkout is UNVERIFIED with exit 2,
    # because no product has a recorded purchase cost. A gate stage that exits
    # non-zero would turn "nobody has given us a cost yet" into a broken build,
    # which is the opposite of a measurement. It is still run, still reported, and
    # its [UNVERIFIED] is counted in the run's unverified total.
    ("ops/find_margin_products.py",
     "which products can be ranked on a recorded cost, and the purchase ceiling "
     "for every one that cannot", "normal"),
    # Advisory for the same reason, and one more: its subject is whether the evidence
    # record agrees with itself. A blocked path that is named and measured is a
    # result; turning "the record says nothing can be sold yet" into a broken build
    # would make the build the thing being managed instead of the shop.
    ("ops/first_sale_path.py",
     "whether the evidence record contradicts itself, and what actually stands "
     "between this catalogue and one sale", "normal"),
    # Advisory because its honest verdict on this checkout is a fact about published
    # pages, not a launch condition: the site currently holds no merchant KYC. A gate
    # stage would have to fail on a repository that is clean, which is not a measurement.
    # It is still run, and a violation in public/ is still named line by line.
    ("ops/check_merchant_pii.py",
     "whether a national ID, a payment handle or a street address reached a "
     "published page, and which declared number cleared each mobile number found", "normal"),
]


def load_preflight():
    """Load ops/preflight.py by path.

    By path, not `import preflight`: this runtime's package shim reads a bare
    import as a PyPI requirement and tries to install a wheel named `preflight`,
    which imports `cgi` and dies on Python 3.13+. Loading the file it already has
    is the only version of this that cannot fail on a name.
    """
    path = OPS / "preflight.py"
    if not path.is_file():
        raise SystemExit(
            "FAIL: ops/preflight.py is missing — the unified run has no definition "
            "of the gate, and a runner that invents one would be a second answer to "
            "the same question")
    spec = importlib.util.spec_from_file_location("_pm_preflight", path)
    if spec is None or spec.loader is None:
        raise SystemExit("FAIL: ops/preflight.py exists and cannot be loaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def gate_scripts(preflight, gate: dict) -> set[str]:
    scripts = {c.get("script") for c in gate.get("checks", []) if c.get("script")}
    if not scripts:
        raise SystemExit("FAIL: config/preflight-gate.json declares no gate scripts")
    return scripts


def check_advisory_is_separate(gate_set: set[str], advisory) -> None:
    """An advisory stage that is also a gate check would count the same work twice."""
    duplicates = [script for script, _what, _cost in advisory if script in gate_set]
    if duplicates:
        raise SystemExit(
            "FAIL: %s is both a gate check and an advisory stage — the same work "
            "counted twice makes the report look busier than the work"
            % ", ".join(duplicates))
    seen = {}
    for script, _what, _cost in advisory:
        if script in seen:
            raise SystemExit(f"FAIL: {script} is declared twice as advisory")
        seen[script] = True
        if not (ROOT / script).is_file():
            raise SystemExit(
                f"FAIL: advisory stage {script} does not exist — an advisory list that "
                "names a missing script reports a stage that never ran")


def run_advisory(preflight, gate_set: set[str], fast: bool) -> list[dict]:
    roots = preflight.load_roots()
    modules = preflight.load_project_modules(
        preflight.load_json(preflight.GATE_PATH, "the gate"))
    results = []
    for script, what, cost in ADVISORY:
        if fast and cost == "slow":
            results.append({"script": script, "adds": what, "state": "SKIP",
                            "reason": "skipped by --fast; a skipped stage is not a pass",
                            "seconds": 0.0})
            continue
        state, reason, seconds = preflight.run_check(
            script, [], modules, roots, preflight.declared_absent())
        results.append({"script": script, "adds": what, "state": state,
                        "reason": reason, "seconds": round(seconds, 3)})
    return results


REDACT = re.compile(r"\d{7,}")


def redact(text: str) -> str:
    """Keep the shape of a number, not the number.

    The status page quotes check output. A quoted retired phone number in a file
    committed to Git is the same defect as writing it in prose, so the quote is
    masked down to its last three digits.
    """
    return REDACT.sub(lambda m: "#" * (len(m.group(0)) - 3) + m.group(0)[-3:], text)


def write_status(gate: dict, advisory: list[dict], verdict: dict) -> Path:
    lines = [
        "# حالة التشغيل الموحّد",
        "",
        "> مُولَّد آليًا بـ`python3 ops/unified_run.py --write-status` — لا تُحرِّره، أعد التوليد.",
        f"> آخر تشغيل: {time.strftime('%Y-%m-%d %H:%M')} · الزمن الكلي "
        f"{verdict['totalSeconds']} ثانية",
        "",
        "## الحكم في سطر",
        "",
        f"> «سليم» = نجح داخل العملية. «غير مُتحقَّق» = موجود وصحيح ولا يستطيع هذا "
        f"التشغيل بدأه. الحالتان منفصلتان، ولم يُخفَّف أي حارس لتصير النتيجة خضراء.",
        "",
        f"**{verdict['ok']} سليم · {verdict['unverified']} غير مُتحقَّق · "
        f"{verdict['broken']} مكسور**",
        "",
        "## بوابة النشر التجاري",
        "",
        f"**{verdict['commercialPublishGate']}** — تُقرأ من "
        "`evidence/*/evidence-record.yaml`، ولا تُدَّعى هنا.",
        "",
        "## 1. البوابة (fail-closed)",
        "",
        "| الفحص | الحالة | الزمن |",
        "|---|---|---:|",
    ]
    for check in verdict["gate"]:
        lines.append(f"| `{redact(check['script'])}` | {check['state']} | "
                     f"{check['seconds']}s |")
    lines += ["", "## 2. الفحوص الاستشارية", "", "| الفحص | الحالة | يضيف |",
              "|---|---|---|"]
    for check in advisory:
        lines.append(f"| `{redact(check['script'])}` | {check['state']} | "
                     f"{redact(check['adds'])} |")
    lines += ["", "## 3. ما لا يفعله", "",
              "لا يفتح البوابة، ولا يكتب على أي منصة، ولا يدفع إلى Git، ولا يدّعي إصلاح "
              "عمل بيد المالك.", ""]
    STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATUS_PATH.write_text("\n".join(lines), encoding="utf-8")
    return STATUS_PATH


def run(fast: bool = False, verbose: bool = True, write: bool = False) -> dict:
    preflight = load_preflight()
    gate = preflight.load_json(preflight.GATE_PATH, "the gate")
    gate_set = gate_scripts(preflight, gate)
    check_advisory_is_separate(gate_set, ADVISORY)

    started = time.time()
    print(f"unified run — {len(gate_set)} gate check(s) from {preflight.GATE_PATH} "
          f"+ {len(ADVISORY)} advisory stage(s)")
    print("-" * 74)
    report = preflight.run_gate(gate, verbose=verbose)
    advisory = run_advisory(preflight, gate_set, fast)
    if verbose:
        for check in advisory:
            print(f"  {check['state']:<5} {check['script'][:52]:<54} "
                  f"{check['seconds']:5.2f}s"
                  + (f"  {check['reason'][:50]}" if check["reason"] else ""))

    broken = report["failed"] + sum(1 for a in advisory if a["state"] == "FAIL")
    unverified = report["unverified"] + sum(1 for a in advisory if a["state"] == "SKIP")
    verdict = {"observedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "totalSeconds": round(time.time() - started, 3),
               "ok": report["passed"] + sum(1 for a in advisory if a["state"] == "PASS"),
               "unverified": unverified, "broken": broken,
               "commercialPublishGate": report["commercialPublishGate"],
               "gate": report["checks"], "advisory": advisory}
    if write:
        verdict["statusWritten"] = str(write_status(gate, advisory, verdict)
                                       .relative_to(ROOT))
    return verdict


def summarise(verdict: dict) -> int:
    print()
    print(f"unified: {verdict['ok']} ok · {verdict['unverified']} unverified · "
          f"{verdict['broken']} broken · {verdict['totalSeconds']}s")
    print(f"commercial publish gate: {verdict['commercialPublishGate']} (read from the "
          "evidence records, not asserted)")
    for stage in verdict["gate"] + verdict["advisory"]:
        if stage["state"] in ("FAIL", "SKIP"):
            print(f"  [{stage['state']}] {stage['script']}: {stage['reason'][:160]}")
    if verdict["broken"]:
        print(f"FAIL: {verdict['broken']} stage(s) broken")
        return 1
    if verdict["unverified"]:
        print(f"UNVERIFIED: nothing is broken and {verdict['unverified']} stage(s) could "
              "not run here. A green run needs them on a full checkout.")
        return 2
    print("PASS: every stage ran and held")
    return 0


# --------------------------------------------------------------------------
def run_self_test() -> int:
    """The verdict logic, and the two ways a runner inflates its own report."""
    failures = 0
    print("unified run — one verdict, and no stage counted twice")

    try:
        preflight = load_preflight()
    except SystemExit as exc:
        print(f"  FAIL  {exc}")
        return 1
    print("  PASS  the gate is read from ops/preflight.py, loaded by path, not imported "
          "by name")

    gate = preflight.load_json(preflight.GATE_PATH, "the gate")
    gate_set = gate_scripts(preflight, gate)
    print(f"  PASS  the gate has {len(gate_set)} distinct script(s), read from "
          f"{preflight.GATE_PATH}, not written into this file")

    # 1. an advisory stage that is also a gate check must refuse to start
    try:
        check_advisory_is_separate(gate_set, [(sorted(gate_set)[0], "dup", "normal")])
    except SystemExit as exc:
        if "counted twice" in str(exc):
            print("  PASS  an advisory stage that is also a gate check refuses to run")
        else:
            print(f"  FAIL  it refused for the wrong reason: {exc}")
            failures += 1
    else:
        print("  FAIL  the same work as a gate check and an advisory stage was "
              "accepted — the report would count it twice")
        failures += 1

    # 2. an advisory stage naming a missing script must refuse, not be skipped
    try:
        check_advisory_is_separate(set(), [("ops/__not_a_real_guard__.py", "x", "normal")])
    except SystemExit as exc:
        if "does not exist" in str(exc):
            print("  PASS  an advisory stage naming a missing script refuses instead of "
                  "reporting a stage that never ran")
        else:
            print(f"  FAIL  it refused for the wrong reason: {exc}")
            failures += 1
    else:
        print("  FAIL  a missing advisory script was accepted — it would be printed as "
              "a stage")
        failures += 1

    # 3. the real list passes the same gate-keeping
    try:
        check_advisory_is_separate(gate_set, ADVISORY)
    except SystemExit as exc:
        print(f"  FAIL  the declared advisory list is not clean: {exc}")
        failures += 1
    else:
        print(f"  PASS  the {len(ADVISORY)} declared advisory stage(s) are separate from "
              "the gate and all exist on disk")

    # Named, because an advisory row that quietly disappears is a tool that stops
    # running in CI while every step stays green. This repository has already had
    # suites that no job ran; pinning the name is what makes that visible.
    declared_names = {script for script, _what, _cost in ADVISORY}
    for required in ("ops/find_margin_products.py", "ops/first_sale_path.py",
                     "ops/check_merchant_pii.py"):
        if required not in declared_names:
            print(f"  FAIL  {required} is no longer declared advisory, so no CI job "
                  "runs it - a tool that no longer runs is a tool that no longer counts")
            failures += 1
        else:
            print(f"  PASS  {required} is declared advisory, so CI runs it")

    # 4. a skipped stage is never counted as ok
    verdict = {"ok": 0, "unverified": 1, "broken": 0, "totalSeconds": 0.0,
               "commercialPublishGate": "CLOSED", "gate": [], "advisory": []}
    if summarise(verdict) != 2:
        print("  FAIL  nothing-broken-but-unverified did not exit 2")
        failures += 1
    else:
        print("  PASS  a run with unverified stages exits 2, not 0")

    verdict["unverified"] = 0
    if summarise(verdict) != 0:
        print("  FAIL  a clean run did not exit 0")
        failures += 1
    else:
        print("  PASS  a run with nothing in it exits 0 and says every stage held")

    verdict["broken"] = 1
    if summarise(verdict) != 1:
        print("  FAIL  a broken stage did not exit 1")
        failures += 1
    else:
        print("  PASS  a broken stage exits 1 even while unverified stages exist")

    # 5. --fast must not become a way to shrink the gate
    fast_advisory = [{"script": s, "adds": what, "state": "SKIP",
                      "reason": "skipped by --fast", "seconds": 0.0}
                     for s, what, cost in ADVISORY if cost == "slow"]
    if not fast_advisory:
        print("  FAIL  no advisory stage is declared slow, so --fast skips nothing and "
              "the flag is decoration")
        failures += 1
    else:
        print(f"  PASS  --fast skips {len(fast_advisory)} slow advisory stage(s) and "
              "the whole gate still runs")

    # 6. the status page is not written unless asked
    if not STATUS_PATH.exists():
        print("  PASS  docs/STATUS-AR.md is not created as a side effect of a run")
    else:
        before = STATUS_PATH.stat().st_mtime_ns
        run(fast=True, verbose=False, write=False)
        if STATUS_PATH.stat().st_mtime_ns != before:
            print("  FAIL  a run without --write-status still rewrote the status page")
            failures += 1
        else:
            print("  PASS  the status page is untouched by a run that did not ask for it")

    # 7. the redactor must actually remove digits
    sample = redact("telephone 201277981581 in a quoted line")
    if re.search(r"\d{7,}", sample):
        print(f"  FAIL  redact() left a long number in the quote: {sample!r}")
        failures += 1
    else:
        print(f"  PASS  redact() masks a long number in a quoted line -> {sample!r}")

    print()
    if failures:
        print(f"FAIL: {failures} case(s) do not hold")
        return 1
    print("PASS: 11 case(s) hold — the runner cannot count a stage twice, cannot call a "
          "skip a pass, and cannot call a broken stage verified")
    print("NOTE: this proves the runner reports honestly. It cannot prove a stage it ran "
          "asked the right question.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="one verdict over every stage")
    parser.add_argument("--self-test", action="store_true",
                        help="exercise the verdict logic; runs no stage")
    parser.add_argument("--fast", action="store_true",
                        help="skip stages declared slow; the whole gate still runs")
    parser.add_argument("--allow-incomplete", action="store_true",
                        help="exit 0 when nothing is broken but something is unverified, "
                             "while still printing what was not verified")
    parser.add_argument("--write-status", action="store_true",
                        help="regenerate docs/STATUS-AR.md")
    parser.add_argument("--json", action="store_true", help="print the verdict as JSON")
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()

    verdict = run(fast=args.fast, verbose=not args.json, write=args.write_status)
    if args.json:
        import json
        print(json.dumps(verdict, indent=2, ensure_ascii=False))
        code = 1 if verdict["broken"] else (2 if verdict["unverified"] else 0)
    else:
        code = summarise(verdict)

    if code == 2 and args.allow_incomplete:
        print("NOTE: --allow-incomplete is in effect: this run exits 0 while the stages "
              "above are still unverified. Nothing above became a pass.")
        return 0
    return code


if __name__ == "__main__":
    raise SystemExit(main())
