"""Refuse to let a green CI record stand alone when a red one exists beside it.

The situation this closes, measured on 2026-12-11:

  evidence/ci-green-runs-2026-12-11.json says
      criterion: "C04 - required CI checks pass on main"
      verdict:   "SATISFIED as of the newest run recorded here"
  and it is TRUE: the scheduled workflow sync-data.yml succeeded on runs #78-#87
  with no gap.

  evidence/ci-main-red-2026-12-11.json says
      "NOT SATISFIED on 2495d44: the push-triggered CI job fails"
  and that is also TRUE: PM Cosmetics Hub CI #891 failed on npm test because
  server/lib/sku.mjs is absent from main while four modules import it.

Both are accurate. The danger is not either file, it is a reader taking the first
one alone. The scheduled workflow runs only `npm ci` and `npm run validate`, and
`validate` is four scripts that do not include `npm test` — so a workflow that
never runs the tests can report green while the workflow that does run them is
red, on the same commit.

So the rule is not "green is a lie". The rule is: a green record that names a
criterion must name the record that contradicts it, in the same file, where a
reader will see it. A caveat that lives in a different file is not a caveat.

    python3 ops/check_evidence_ci_honesty.py
    python3 ops/check_evidence_ci_honesty.py --self-test
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / "evidence"

# Keys under which a record may point at the record that contradicts it. Any one
# is enough; naming is the requirement, not the spelling.
CROSS_REF = ("contradictedBy", "seeAlso", "deferredTo", "notTheWholePictureBecause")


def records() -> list[tuple[Path, dict]]:
    out: list[tuple[Path, dict]] = []
    if not EVIDENCE.is_dir():
        return out
    for path in sorted(EVIDENCE.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if isinstance(data, dict):
            out.append((path, data))
    return out


def is_green_verdict(data: dict) -> bool:
    verdict = str(data.get("verdict", ""))
    return "SATISFIED" in verdict.upper() and "NOT" not in verdict.upper()


def is_red_record(data: dict) -> bool:
    """A record whose own words say something is failing.

    The first version looked only at four top-level keys and so missed
    evidence/ci-main-red-2026-12-11.json entirely: its failure is spelled
    `workflow.conclusion: "failure"`, `failingStep.exitCode: 1` and
    `rootCause.statement`, none of which contains the string "FAIL". The guard
    then reported "0 records admitting failure" about a file whose title says
    main is red — a guard blind to the thing it was written for. It scans the
    whole record now, and keys off a non-zero exit code as well as words.
    """
    blob = json.dumps(data, ensure_ascii=False)
    markers = ('"conclusion": "failure"', '"conclusion":"failure"',
               '"exitCode": 1', '"exitCode":1',
               'ERR_MODULE_NOT_FOUND')
    if any(marker in blob for marker in markers):
        return True
    # A failure spelled in prose in the record's own verdict field.
    verdict = str(data.get("honestVerdict") or data.get("verdict") or "")
    if verdict.upper().startswith("NOT SATISFIED"):
        return True
    # A conclusion buried anywhere, not only at the top level.
    return '"conclusion": "failure"' in blob or '"failed"' in blob


def names(data: dict, target: str) -> bool:
    blob = json.dumps(data, ensure_ascii=False)
    return target in blob


def audit(pairs: list[tuple[Path, dict]]) -> tuple[list[str], int, int]:
    green = [(p, d) for p, d in pairs if is_green_verdict(d)]
    red = [(p, d) for p, d in pairs if is_red_record(d)]
    problems: list[str] = []

    for path, data in green:
        criterion = str(data.get("criterion", "")).strip()
        if not criterion:
            # A satisfied verdict with no stated criterion is unauditable.
            problems.append(
                f"{path.name} declares a SATISFIED verdict but no criterion, so "
                f"nobody can tell what it is satisfied about"
            )
            continue
        if not red:
            continue
        # There is a red record; the green one must point at it.
        if any(names(data, rp.name) for rp, _ in red):
            continue
        problems.append(
            f"{path.name} claims {criterion!r} SATISFIED while "
            f"{', '.join(rp.name for rp, _ in red)} records a failure — name the "
            f"contradicting record in this file under one of {CROSS_REF}, or a "
            f"reader takes this file alone"
        )
    return problems, len(green), len(red)


def main() -> int:
    pairs = records()
    if not pairs:
        # An evidence directory that yields no records is not a clean one.
        print("FAIL: no readable evidence record found; this guard checked nothing")
        return 2

    problems, greens, reds = audit(pairs)
    print("PM COSMETICS HUB — CI evidence honesty")
    print("-" * 58)
    print(f"evidence records read : {len(pairs)}")
    print(f"green/SATISFIED       : {greens}")
    print(f"records admitting failure : {reds}")

    if problems:
        print("\nFAIL")
        for problem in problems:
            print(f"  - {problem}")
        return 1

    print("\nPASS: every satisfied criterion names the record that qualifies it")
    return 0


def self_test() -> int:
    ok = fail = 0

    def check(name: str, cond: bool, detail: str = "") -> None:
        nonlocal ok, fail
        if cond:
            ok += 1
            print(f"  PASS  {name}")
        else:
            fail += 1
            print(f"  FAIL  {name} {detail}")

    green_bare = (Path("evidence/g.json"), {
        "criterion": "C04 - required CI checks pass on main",
        "verdict": "SATISFIED as of the newest run recorded here"})
    green_linked = (Path("evidence/g.json"), {
        "criterion": "C04 - required CI checks pass on main",
        "verdict": "SATISFIED as of the newest run recorded here",
        "contradictedBy": "evidence/r.json"})
    red = (Path("evidence/r.json"), {
        "failingStep": {"step": "npm test", "exitCode": 1},
        "rootCause": {"statement": "main does not contain server/lib/sku.mjs"},
        "whyThisMattersForC04": {"honestVerdict": "NOT SATISFIED on 2495d44"}})
    green_no_criterion = (Path("evidence/g.json"), {"verdict": "SATISFIED"})
    negative = (Path("evidence/g.json"), {
        "criterion": "C04", "verdict": "NOT SATISFIED on 2495d44"})

    def classify(pairs):
        return sum(1 for _, d in pairs if is_red_record(d))

    def case(name, pairs, want_problems, want_reds=None):
        problems, _, reds = audit(pairs)
        good = len(problems) == want_problems
        if want_reds is not None:
            good = good and classify(pairs) == want_reds
        check(name, good, f"problems={problems} reds={classify(pairs)}")

    case("a green record beside a red one and naming it is allowed",
         [green_linked, red], 0)
    case("a green record beside a red one that it does not name fails",
         [green_bare, red], 1)
    case("the same green record alone is not a problem — nothing contradicts it",
         [green_bare], 0)
    case("a satisfied verdict with no criterion fails", [green_no_criterion, red], 1)
    case("a red record is never itself a problem", [red], 0)
    case("a NOT SATISFIED verdict is not treated as green", [negative, red], 0)
    # Classifying prose: a record that merely SAYS the word "fails" about something
    # else is not a failure record. This was measured — the first marker set counted
    # the green record itself as red because its honestReadOfC04 says "...fails".
    green_mentions_failure = (Path("evidence/g.json"), {
        "criterion": "C04", "verdict": "SATISFIED as of the newest run recorded here",
        "honestReadOfC04": "NOT SATISFIED on 2495d44 — the CI check fails.",
        "contradictedBy": ["evidence/r.json"]})
    case("a green record that mentions a failure in prose is not itself a red record",
         [green_mentions_failure, red], 0, want_reds=1)
    check("is_green_verdict reads NOT SATISFIED as not green",
          not is_green_verdict(negative[1]))
    check("is_red_record sees a failure in a nested key", is_red_record(red[1]))
    check("is_red_record does not call a plain success red",
          not is_red_record({"verdict": "SATISFIED", "conclusion": "success"}))
    # The real file, as committed: the exact shape the first version missed.
    real = (Path("evidence/ci-main-red-2026-12-11.json"),
            {"workflow": {"conclusion": "failure", "runNumber": 891},
             "failingStep": {"step": "npm test", "exitCode": 1},
             "rootCause": {"statement": "main does not contain server/lib/sku.mjs"}})
    check("is_red_record sees the real red record's shape", is_red_record(real[1]))

    print(f"{ok}/{ok + fail} self-tests passed")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    if "--self-test" in sys.argv[1:]:
        raise SystemExit(self_test())
    raise SystemExit(main())
