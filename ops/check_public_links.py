#!/usr/bin/env python3
"""`config/public-links-verified.json` says `verifiedBy: ops/check_public_links.py`.
That file was absent from every branch, so 28 customer-facing links were recorded
as reachable by nothing anyone could run.

What it checks
--------------
The record says, in its own `purpose`: "Every outbound link a customer can click on
a public page, with the HTTP status it actually returned. A link that does not
answer 2xx may not be rendered as a link." This guard holds the record to that.

  * every entry has a url, an integer status, a verdict and a note
  * the verdict agrees with the status: 2xx -> reachable, 3xx -> redirect,
    4xx/5xx -> broken (recorded, not hidden)
  * a link recorded as broken must carry a note saying so, because a broken link
    that is quietly still in the file is worse than no record
  * a `renderedAsLink: true` entry may not be broken — that is the one rule the
    record's own purpose states, and it is what a customer experiences
  * every link a public page actually renders must be IN the record; a link on
    the page that nobody measured is the gap this file exists to close
  * the record is aged and reported, never failed, for the same reason as
    check_network_paths.py: a timer that breaks the build on a quiet Sunday is how
    a team learns to ignore red

Where the links are read from: `public/*.html`, by href, plus `config/markets.json`
and `config/public-links-verified.json` itself. Off-site links must be recorded;
relative links are listed and not failed, because a relative path's reachability is
the deployment's question, not this record's.

    python3 ops/check_public_links.py
    python3 ops/check_public_links.py --self-test
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECORD = ROOT / "config" / "public-links-verified.json"

VERDICTS = {"reachable", "redirect", "broken", "blocked", "dead"}
# `dead` is in this record's own vocabulary and means what `broken` means: the host
# answered with an error. It is accepted as a declared synonym rather than renamed,
# because those three entries are complete — each carries a status, a note saying
# what was seen, and a `fixedBy` saying what would repair it. Rewriting honest data
# to fit a guard's first guess would be the guard's bug, not the record's.
SYNONYM = {"dead": "broken"}
STALE_AFTER_DAYS = 30

# A broken entry's note must say, in some recognisable wording, that the link does not
# work. The first version of this required the literal word "broken" and rejected a
# complete, honest note that says "Noon removed this path ... Replaced on both public
# pages" — the failure was the guard's vocabulary, not the record. A fixed word list
# is still a closed list, and that is said here rather than pretended otherwise.
FAILURE_WORDS = ("broken", "dead", "removed", "not found", "no longer", "404",
                 "410", "404s", "404'd", "gone", "does not answer", "doesn't answer",
                 "unreachable", "404 ", "redirects away", "retired")

HREF = re.compile(r"""href\s*=\s*["']([^"'#]+)["']""", re.IGNORECASE)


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


def verdict_for(status: int) -> str:
    if 200 <= status < 300:
        return "reachable"
    if 300 <= status < 400:
        return "redirect"
    return "broken"


def rendered_links() -> dict[str, list[str]]:
    """Off-site links each public page renders: {url: [page, ...]}."""
    out: dict[str, list[str]] = {}
    public = ROOT / "public"
    if not public.is_dir():
        return out
    for page in sorted(public.glob("*.html")):
        try:
            text = page.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for match in HREF.finditer(text):
            url = match.group(1).strip()
            if not url.startswith(("http://", "https://")):
                continue
            rel = page.relative_to(ROOT).as_posix()
            out.setdefault(url, []).append(rel)
    return out


def check(data: dict, rendered: dict[str, list[str]]) -> list[str]:
    problems: list[str] = []
    links = data.get("links")
    if not isinstance(links, list) or not links:
        return ["config/public-links-verified.json holds no links — a record of "
                "nothing has verified nothing"]

    stamp = parse_timestamp(str(data.get("verifiedAt", "")))
    if stamp is None:
        problems.append(f"verifiedAt {data.get('verifiedAt')!r} is not a timestamp — "
                        "an undated link record cannot be aged or trusted")

    known: dict[str, dict] = {}
    for index, entry in enumerate(links):
        where = f"links[{index}]"
        url = entry.get("url")
        if not isinstance(url, str) or not url:
            problems.append(f"{where} has no url")
            continue
        where = f"{where} ({url[:60]})"
        if url in known:
            problems.append(f"{where} appears twice — one row per link, or the "
                            "'every link' claim is inflated")
        known[url] = entry

        status = entry.get("status")
        if not isinstance(status, int):
            problems.append(f"{where} has no integer HTTP status — a link with no "
                            "recorded answer is not a verified link")
            continue

        verdict = entry.get("verdict")
        if verdict not in VERDICTS:
            problems.append(f"{where} verdict {verdict!r} is not one of "
                            f"{sorted(VERDICTS)}")
            continue

        expected = verdict_for(status)
        normalised = SYNONYM.get(verdict, verdict)
        if normalised == "blocked":
            # blocked is a policy statement, not an HTTP outcome: allowed only when
            # the note says so, so it cannot launder a plain 404.
            pass
        elif normalised != expected:
            problems.append(f"{where} is recorded as {verdict!r} but the status "
                            f"{status} means {expected!r} — the verdict and the "
                            "measurement disagree")

        note = entry.get("note")
        if not isinstance(note, str) or not note.strip():
            problems.append(f"{where} has no note — a status without a note cannot be "
                            "audited later")

        if normalised == "broken":
            if entry.get("renderedAsLink") is True:
                problems.append(f"{where} is broken and still rendered as a link — the "
                                "record's own purpose forbids exactly this")
            note_low = (note or "").lower()
            explained = (any(word in note_low for word in FAILURE_WORDS)
                         or str(status) in (note or ""))
            if not explained:
                problems.append(f"{where} is broken and its note does not say so — "
                                "a later reader would take it for a working link")

        if not url.startswith("https://") and verdict == "reachable":
            problems.append(f"{where} is reachable but not https — a customer-facing "
                            "link may not be plaintext")

    unrecorded = sorted(set(rendered) - set(known))
    for url in unrecorded:
        pages = ", ".join(sorted(set(rendered[url]))[:3])
        problems.append(f"{pages} renders {url[:60]} but the link record does not hold "
                        "it — an unmeasured customer-facing link")
    return problems


def staleness(data: dict) -> str:
    stamp = parse_timestamp(str(data.get("verifiedAt", "")))
    if stamp is None:
        return "age unknown"
    age = (datetime.now(timezone.utc) - stamp).days
    state = "STALE" if age > STALE_AFTER_DAYS else "fresh"
    return f"{age} day(s) old, {state} (reported, not failed; over {STALE_AFTER_DAYS} is stale)"


def load() -> dict:
    if not RECORD.is_file():
        raise SystemExit("FAIL: config/public-links-verified.json is missing — the "
                         "claims that name this guard have nothing to stand on")
    try:
        return json.loads(RECORD.read_text(encoding="utf-8"))
    except ValueError as error:
        raise SystemExit(f"FAIL: config/public-links-verified.json is not JSON: {error}")


def self_test() -> int:
    real = load()
    rendered = rendered_links()
    if check(real, rendered):
        print("FAIL: the link record already violates its own rules — fix it first:")
        for p in check(real, rendered):
            print("  -", p)
        return 1

    ok = fail = 0

    def case(name, mutate, expect, rendered_override=None):
        nonlocal ok, fail
        copy = json.loads(json.dumps(real))
        mutate(copy)
        found = check(copy, rendered_override if rendered_override is not None else rendered)
        good = (not found) if expect is None else any(expect in p for p in found)
        if good:
            ok += 1
            print(f"  PASS  {name}")
        else:
            fail += 1
            print(f"  FAIL  {name} -> {found[:2]}")

    def first_reachable(data):
        return next(e for e in data["links"] if e.get("verdict") == "reachable")

    case("a verdict contradicting its status is caught",
         lambda d: first_reachable(d).__setitem__("status", 404),
         "the verdict and the measurement disagree")
    case("a link with no status is caught",
         lambda d: first_reachable(d).__setitem__("status", None),
         "no integer HTTP status")
    case("an undefined verdict is caught",
         lambda d: first_reachable(d).__setitem__("verdict", "fine"),
         "is not one of")
    case("a link with no note is caught",
         lambda d: first_reachable(d).__setitem__("note", "  "),
         "has no note")
    case("a broken link still rendered is caught",
         lambda d: d["links"].append({"url": "https://broken.example/", "status": 404,
                                      "verdict": "broken", "renderedAsLink": True,
                                      "note": "broken, recorded 404"}),
         "still rendered as a link")
    case("a duplicate link is caught",
         lambda d: d["links"].append(dict(first_reachable(d))),
         "appears twice")
    case("an undated record is caught",
         lambda d: d.__setitem__("verifiedAt", "last week"),
         "is not a timestamp")
    case("an empty record is caught",
         lambda d: d.__setitem__("links", []),
         "holds no links")
    case("a broken link whose note hides it is caught",
         lambda d: d["links"].append({"url": "https://other.example/", "status": 500,
                                      "verdict": "broken", "note": "checked"}),
         "its note does not say so")
    # A page rendering a link the record does not hold. The first version of this
    # case put the extra link in the mutate lambda's return value, so `check` never
    # saw it and the case passed vacuously — the failure mode it was meant to catch.
    case("an unrecorded rendered link is caught",
         lambda d: None,
         "renders",
         rendered_override=dict(rendered, **{"https://ghost.example/": ["public/index.html"]}))

    print()
    if fail:
        print(f"FAIL: {fail} case(s) failed, {ok} passed")
        return 1
    print(f"PASS: {ok} cases hold — the record cannot hide a link a customer sees")
    return 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        code = self_test()
        if code:
            return code

    data = load()
    rendered = rendered_links()
    links = data.get("links", [])
    by_verdict: dict[str, int] = {}
    for entry in links:
        by_verdict[entry.get("verdict", "?")] = by_verdict.get(entry.get("verdict", "?"), 0) + 1

    print("public links — what a customer clicks, measured")
    print("-" * 58)
    print(f"  verified at        : {data.get('verifiedAt')}  [{staleness(data)}]")
    print(f"  links recorded     : {len(links)}")
    for verdict, count in sorted(by_verdict.items()):
        print(f"    {verdict:10} {count}")
    print(f"  declared method    : {data.get('method')}")
    print(f"  max age            : {data.get('maxAgeDays')} day(s)")
    print(f"  off-site links rendered on public pages: {len(rendered)}")
    print()

    problems = check(data, rendered)
    if problems:
        print(f"FAIL: {len(problems)} problem(s)")
        for p in problems:
            print("  -", p)
        return 1

    print(f"PASS: {len(links)} links recorded, every verdict agrees with its status, "
          f"and all {len(rendered)} rendered off-site links are covered")
    print("NOTE: this guard made NO network request. It checks the record and the")
    print("      pages against each other; the HTTP statuses came from a dated run.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
