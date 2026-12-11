#!/usr/bin/env python3
"""Six config claims name this guard as their evidence. It must exist and measure.

`config/account-integration-matrix.json`, `config/canonical-state.json`,
`config/empire-unified-registry.json` and `config/store-platform-account-registry.json`
all carry `"verifiedBy": "ops/check_network_paths.py"`, and the file was absent from
every branch. That is the worst kind of claim: it reads as evidence and cannot be
run, which is exactly what the verified-claims audit was written about.

What this guard does — and does not — do
----------------------------------------
It verifies the OBSERVATION RECORD, not the network. `config/network-paths.json`
holds what was actually seen (`observedAt`, one row per URL with the status it
returned, how many attempts, and why the path matters). This guard re-checks that
the record is internally honest:

  * every URL is https, and no URL appears twice
  * `requiredAnswered` equals the number of required rows that actually answered —
    a record may not report more success than it holds rows for
  * every required row is answered: a required path that did not answer fails the
    build, because "the storefront is up" is not a claim to leave unmeasured
  * every informational row states `why`, so an absence is a recorded fact rather
    than an omission
  * every verdict is one of the declared tokens, so a new word cannot enter
    silently and mean something nobody defined
  * a stale record is REPORTED, not failed

That last line is deliberate. Failing on age would turn this into a timer that
breaks the build on a quiet Sunday, and the repository has already learned that a
red light nobody can fix teaches people to ignore red. Staleness is printed with
its age so a reader can see it, and the guard's own output says it made no request.

    python3 ops/check_network_paths.py
    python3 ops/check_network_paths.py --self-test
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECORD = ROOT / "config" / "network-paths.json"

VERDICTS = {
    "REACHABLE", "REACHABLE_AUTH_REQUIRED", "REACHABLE_ABSENT", "UNREACHABLE",
}
TIERS = {"required", "informational"}
STALE_AFTER_DAYS = 30


def parse_timestamp(value: str) -> datetime | None:
    text = (value or "").strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        stamp = datetime.fromisoformat(text)
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp


def answered(row: dict) -> bool:
    """Did this path answer?

    A recorded HTTP status is an answer, including 401 and 404 — the host replied.
    `status: null` with an error is not an answer, whatever the error's name.
    """
    return isinstance(row.get("status"), int)


def check(data: dict) -> list[str]:
    problems: list[str] = []
    results = data.get("results")
    if not isinstance(results, list) or not results:
        return ["config/network-paths.json holds no results — a record of nothing "
                "has verified nothing"]

    for key in ("observedAt", "requiredAnswered", "requiredTotal", "attemptsPerHost"):
        if key not in data:
            problems.append(f"the record omits '{key}'")

    stamp = parse_timestamp(str(data.get("observedAt", "")))
    if stamp is None:
        problems.append(f"observedAt {data.get('observedAt')!r} is not a timestamp — "
                        "an undated observation cannot be aged or trusted")

    seen: dict[str, int] = {}
    required = informational = 0
    for index, row in enumerate(results):
        where = f"results[{index}]"
        url = row.get("url")
        if not isinstance(url, str) or not url:
            problems.append(f"{where} has no url")
            continue
        where = f"{where} ({url})"
        if not url.startswith("https://"):
            problems.append(f"{where} is not https")
        if url in seen:
            problems.append(f"{where} repeats results[{seen[url]}] — one measurement "
                            "per path, or the count is inflated")
        seen[url] = index

        tier = row.get("tier")
        if tier not in TIERS:
            problems.append(f"{where} tier {tier!r} is not one of {sorted(TIERS)}")
        elif tier == "required":
            required += 1
        else:
            informational += 1

        if row.get("verdict") not in VERDICTS:
            problems.append(f"{where} verdict {row.get('verdict')!r} is not a declared "
                            f"token ({', '.join(sorted(VERDICTS))}) — an undefined word "
                            "is not a measurement")

        if tier == "required" and not answered(row):
            problems.append(f"{where} is a REQUIRED path that did not answer "
                            f"({row.get('error') or 'no status'}) — the build may not "
                            "call a required path fine when it never replied")

        if tier == "informational":
            why = row.get("why")
            if not isinstance(why, str) or not why.strip():
                problems.append(f"{where} is informational with no 'why' written down — "
                                "an unrecorded absence is an omission, not a fact")

        attempts = row.get("attempts")
        if not isinstance(attempts, int) or attempts < 1:
            problems.append(f"{where} does not record how many attempts it took")
        elif attempts > 1 and answered(row) and row.get("verdict") == "REACHABLE":
            problems.append(f"{where} answered only after {attempts} attempts but is "
                            "recorded as plainly REACHABLE — that hides a flaky path")

    if data.get("requiredTotal") != required:
        problems.append(f"requiredTotal says {data.get('requiredTotal')!r} but the "
                        f"record holds {required} required row(s)")
    if data.get("requiredAnswered") != required:
        problems.append(f"requiredAnswered says {data.get('requiredAnswered')!r} but "
                        f"{required} required row(s) answered — a record may not claim "
                        "more success than it holds")
    if data.get("requiredTotal") != required or data.get("requiredAnswered") != required:
        pass
    if isinstance(data.get("requiredFlaky"), list) and data["requiredFlaky"]:
        problems.append(f"requiredFlaky lists {data['requiredFlaky']} — a flaky required "
                        "path is not a passing required path")

    if informational == 0 and results:
        problems.append("no informational row — the record cannot be distinguishing "
                        "what must work from what was merely looked at")
    return problems


def staleness(data: dict) -> str:
    stamp = parse_timestamp(str(data.get("observedAt", "")))
    if stamp is None:
        return "age unknown"
    age = (datetime.now(timezone.utc) - stamp).days
    verdict = "STALE" if age > STALE_AFTER_DAYS else "fresh"
    return f"{age} day(s) old, {verdict} (reported, not failed; over {STALE_AFTER_DAYS} is stale)"


def load() -> dict:
    if not RECORD.is_file():
        raise SystemExit("FAIL: config/network-paths.json is missing — the claims that "
                         "name this guard have nothing to stand on")
    try:
        return json.loads(RECORD.read_text(encoding="utf-8"))
    except ValueError as error:
        raise SystemExit(f"FAIL: config/network-paths.json is not JSON: {error}")


def self_test() -> int:
    real = load()
    if check(real):
        print("FAIL: the record already violates its own rules — fix it first:")
        for p in check(real):
            print("  -", p)
        return 1

    ok = fail = 0

    def case(name, mutate, expect):
        nonlocal ok, fail
        copy = json.loads(json.dumps(real))
        mutate(copy)
        found = check(copy)
        if expect is None:
            good = not found
        else:
            good = any(expect in p for p in found)
        if good:
            ok += 1
            print(f"  PASS  {name}")
        else:
            fail += 1
            print(f"  FAIL  {name} -> {found[:2]}")

    def required_row(data, **kw):
        for row in data["results"]:
            if row.get("tier") == "required":
                row.update(kw)
                return row
        return None

    case("a required path that did not answer fails",
         lambda d: required_row(d, status=None, error="XHRNetworkError"),
         "REQUIRED path that did not answer")
    case("requiredAnswered may not exceed what answered",
         lambda d: d.__setitem__("requiredAnswered", d["requiredAnswered"] + 1),
         "requiredAnswered says")
    case("requiredTotal must match the rows",
         lambda d: d.__setitem__("requiredTotal", d["requiredTotal"] + 1),
         "requiredTotal says")
    case("an undefined verdict is refused",
         lambda d: d["results"][0].__setitem__("verdict", "PROBABLY_FINE"),
         "not a declared token")
    case("a duplicate url is refused",
         lambda d: d["results"].append(dict(d["results"][0])),
         "repeats results")
    case("a non-https url is refused",
         lambda d: d["results"][0].__setitem__("url", "http://example.invalid/"),
         "is not https")
    case("an informational row must state why",
         lambda d: next(r for r in d["results"]
                        if r.get("tier") == "informational").__setitem__("why", ""),
         "no 'why' written down")
    case("a flaky required path is not a passing one",
         lambda d: d.__setitem__("requiredFlaky", ["https://example.invalid/"]),
         "requiredFlaky lists")
    case("an undated record is refused",
         lambda d: d.__setitem__("observedAt", "yesterday"),
         "is not a timestamp")
    case("an empty record is refused",
         lambda d: d.__setitem__("results", []),
         "holds no results")
    case("an unknown tier is refused",
         lambda d: d["results"][0].__setitem__("tier", "critical"),
         "is not one of")
    case("an answered row after retries is not plainly REACHABLE",
         lambda d: required_row(d, attempts=3),
         "hides a flaky path")

    print()
    if fail:
        print(f"FAIL: {fail} case(s) failed, {ok} passed")
        return 1
    print(f"PASS: {ok} cases hold — the record cannot overstate what it measured")
    return 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        code = self_test()
        if code:
            return code

    data = load()
    results = data.get("results", [])
    required = [r for r in results if r.get("tier") == "required"]

    print("network paths — the observation record, re-checked")
    print("-" * 58)
    print(f"  observed at        : {data.get('observedAt')}  [{staleness(data)}]")
    print(f"  paths recorded     : {len(results)}  ({len(required)} required)")
    print(f"  required answered  : {data.get('requiredAnswered')} of "
          f"{data.get('requiredTotal')}")
    print(f"  attempts per host  : {data.get('attemptsPerHost')}")
    print()
    for row in results:
        mark = "OK  " if answered(row) else "MISS"
        print(f"  {mark} {str(row.get('status')):>4}  {row.get('tier', '?')[:5]:5}  "
              f"{row.get('verdict', '?'):24} {row.get('url', '?')[:64]}")
    print()

    problems = check(data)
    if problems:
        print(f"FAIL: {len(problems)} problem(s) in the observation record")
        for p in problems:
            print("  -", p)
        return 1

    print(f"PASS: {len(required)} required paths answered and the record is internally "
          "consistent")
    print("NOTE: this guard made NO network request. It re-checks a record; the")
    print("      measurement that produced it was a separate, dated run.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
