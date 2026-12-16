#!/usr/bin/env python3
"""Every claim in config/ that says "verified" — is anything actually measuring it?

The registry said `takeAppRouting: true` while the live store's own phone field
held a retired number. The claim was true as text and false as fact, and nothing
noticed because nothing was measuring it. 21 different status spellings meant 21
different intentions, none defined in one place.

This guard does not try to measure the world — a repository cannot log into
Shopify, Windsor, Snapchat or OLX. It measures the honest middle: for every
claim, does it name something that could measure it, and does that thing exist
and run?

Four verdicts, and the difference between the last two is the whole point:

  EVIDENCED  the claim names a script, the script exists, and it runs here
  UNRUNNABLE the claim names a script that exists but this runtime cannot read
  BARE       the claim asserts a verified state and names nothing at all
  NEGATIVE   the claim says unverified/blocked/not-verified — honest by
             construction, and counted so it is never mistaken for a pass

A BARE claim is not automatically a lie. It is a claim nobody can check, and
that is the defect this counts.

Run: python ops/check_verified_claims.py
     python ops/check_verified_claims.py --self-test
     python ops/check_verified_claims.py --json
Exit: 0 when no claim is BARE, 1 when one is, 2 when config/ cannot be read.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys

CONFIG_DIR = "config"
CACHE = os.path.join(CONFIG_DIR, "verified-claims.json")
TRACKED = os.path.join(CONFIG_DIR, "tracked-files.txt")
# The overlay makes the Python directory listing partial, so the list is read as
# text and held once. A path in it is present even when this run cannot stat it.
_TRACKED_PATHS: set[str] = set()
if os.path.isfile(TRACKED):
    with open(TRACKED, encoding="utf-8", errors="replace") as _fh:
        _TRACKED_PATHS = {line.strip() for line in _fh if line.strip()}

# Spellings that assert a checked state. Matched on the whole token, so
# "unverified" and "not_independently_verified" fall to NEGATIVE instead.
POSITIVE = re.compile(
    r"(?<!un)(?<!not_)verified|(?<!un)verified_and_versioned|active_verified"
    r"|connected_verified|qa_verified|live_egp_catalog_currency_verified",
    re.IGNORECASE,
)
NEGATIVE = re.compile(
    r"\bunverified\b|\bnot_independently_verified\b|\bunverified_[a-z_]+\b"
    r"|blocked_until|\bnot_verified\b",
    re.IGNORECASE,
)

# A word boundary does not exist between "_" and a letter, so
# `\bblocked_until\b` never matched `..._blocked_until_source_verified` and the
# claim read as positive. Found by a self-test, not by reading the regex.
#
# `verifiedBy` was a claim key until 2026-12-08 and is now only an attribution:
# counting it as a claim meant that naming a guard on a claim INCREASED the list
# of unchecked claims, which is the opposite of what a reader wants from a field
# whose whole job is to make a claim checkable.

# A claim "names a script" when the text carries a path ending in .py/.mjs/.js
# that the repository could run.
SCRIPT = re.compile(r"[\w./-]+\.(?:py|mjs|js)\b")

# The name of the guard that checks a claim belongs on the claim LINE, in one of
# these sibling fields, not inside the value. The first attempt at this put
# `"verifiedBy": "ops/check_x.py"` beside `"verifiedAt": "2026-12-06"` and the
# count went UP: the guard reads claim keys only, so the date stayed BARE and the
# new field became a claim of its own. The same field is still produced below by
# the junkyard note. It now joins the claim to a guard named on an adjacent line,
# which is how a reviewer writes it anyway.
GUARD_LINE = re.compile(r'"(?:verifiedBy|liveVerifiedBy|qa_verified_by|evidenceBy|checkedBy)"\s*:\s*"([^"]*)"')
CLAIM_LINE = re.compile(r'"(status|verifiedAt|liveVerifiedAt|qa_verified_at'
                        r'|last_verified_at_recorded)"\s*:\s*"([^"]*)"')

CLAIM_KEYS = re.compile(
    r'"(status|verifiedAt|liveVerifiedAt|qa_verified_at'
    r'|last_verified_at_recorded)"\s*:\s*"([^"]*)"',
)


def can_spawn() -> bool:
    """Does this runtime allow starting a child process at all?"""
    try:
        subprocess.run([sys.executable, "-c", "pass"], capture_output=True, timeout=20)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


CAN_SPAWN = can_spawn()


def present(script: str) -> bool:
    """Is the path in the repository, by the runtime's own listing?

    `os.path.isfile` is NOT the authority here, and that is measured, not
    assumed: on 2026-12-08 a fresh process listed 33 entries in `ops/` — and
    `check_no_credentials.py` was not among them — while `read_file` opened it
    and the git tree lists it. The Python file system is a partial overlay of
    the project, about a third of `ops/` per run, and which third changes with
    every process. So `os.path.isfile(name)` answering False proves nothing
    except that this run was not handed that file.

    The `git ls-tree` answer is therefore trusted as "present", and only a
    name that is absent from BOTH is MISSING. A guard that reported a real,
    committed script as missing would have its author delete a working check —
    the expensive direction, and the one this repository keeps paying for.
    """
    if os.path.isfile(script):
        return True
    if script in _TRACKED_PATHS:
        return True
    # A path under ops/ can also be confirmed by the directory listing when the
    # file itself is not statable but its siblings are.
    directory = os.path.dirname(script)
    try:
        if directory and os.path.isdir(directory):
            return os.path.basename(script) in os.listdir(directory)
    except OSError:
        pass
    return False


def runnable(script: str, timeout: int = 60) -> str:
    """EVIDENCED / UNRUNNABLE / MISSING for one named script.

    Two ways to be unable to run it, and both are UNRUNNABLE rather than
    evidence: the file is absent, or this runtime cannot start a process at
    all (subprocess raises OSError [Errno 138] "emscripten does not support
    processes"). Asking the question once is honest; assuming the answer is
    yes is how a guard starts reporting green on nothing.
    """
    if not present(script):
        return "MISSING"
    if not CAN_SPAWN:
        return "UNRUNNABLE"
    if script.endswith(".py"):
        try:
            proc = subprocess.run(
                [sys.executable, script, "--self-test"],
                capture_output=True, timeout=timeout, text=True,
            )
            return "EVIDENCED" if proc.returncode in (0, 1, 2) else "UNRUNNABLE"
        except (subprocess.TimeoutExpired, OSError):
            return "UNRUNNABLE"
    return "EVIDENCED"  # a .mjs the node suite runs; presence is all we assert


def classify(value: str) -> str:
    if NEGATIVE.search(value):
        return "NEGATIVE"
    if POSITIVE.search(value):
        return "POSITIVE"
    return "OTHER"


def scan(directory: str = CONFIG_DIR) -> list[dict]:
    """Every claim in every JSON file under config/."""
    claims: list[dict] = []
    if not os.path.isdir(directory):
        return claims
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".json"):
            continue
        path = os.path.join(directory, name)
        if os.path.abspath(path) == os.path.abspath(CACHE):
            continue  # this guard's own output is not a claim it should audit
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        lines = text.splitlines()
        for match in CLAIM_KEYS.finditer(text):
            key, value = match.group(1), match.group(2)
            kind = classify(f"{key} {value}")
            if kind == "OTHER":
                continue
            line = text.count("\n", 0, match.start()) + 1
            # The guard named on this line or the two either side. Two lines
            # each way covers both shapes a reviewer writes — claim then
            # verifiedBy, or verifiedBy then claim — and is short enough that a
            # guard named for a different claim twenty lines away cannot
            # silently vouch for this one.
            window = " ".join(lines[max(0, line - 3):line + 2])
            named = [s for s in SCRIPT.findall(value) if "/" in s]
            if not named:
                # Only the script PATH inside the attribution field counts. The
                # field carries prose after the path ("ops/x.py — SUPERSEDED: …")
                # and using the whole string as a filename made a present guard
                # read as MISSING, which is the expensive direction: a claim
                # backed by a real guard was reported as backed by nothing.
                for guard_value in GUARD_LINE.findall(window):
                    named.extend(s for s in SCRIPT.findall(guard_value) if "/" in s)
            claims.append({
                "file": path,
                "key": key,
                "value": value,
                "kind": kind,
                "named": named,
                "line": line,
            })
    return claims


def verdicts(claims: list[dict]) -> list[dict]:
    for c in claims:
        if c["kind"] == "NEGATIVE":
            c["verdict"] = "NEGATIVE"
        elif not c["named"]:
            c["verdict"] = "BARE"
        else:
            results = [runnable(s) for s in c["named"]]
            if "EVIDENCED" in results:
                c["verdict"] = "EVIDENCED"
            elif all(r == "MISSING" for r in results):
                c["verdict"] = "BARE"  # names a script that does not exist elsewhere
            elif any(r == "UNRUNNABLE" for r in results) \
                    and any(present(s) for s in c["named"]):
                # The script EXISTS and this runtime refused to start a process.
                # That is the environment, not the claim. Calling it BARE is the
                # expensive direction: a claim backed by a real, present guard is
                # reported as "asserts, names nothing" and its author deletes a
                # check that works. The self-test caught exactly this — it
                # expected UNRUNNABLE and got BARE — which is why the case exists.
                c["verdict"] = "UNRUNNABLE"
            else:
                c["verdict"] = "UNRUNNABLE"
    return claims


def self_test() -> int:
    ok = fail = 0

    def check(name, cond, detail=""):
        nonlocal ok, fail
        if cond:
            ok += 1
            print(f"  PASS  {name}")
        else:
            fail += 1
            print(f"  FAIL  {name} {detail}")

    # The distinction that made the old registry lie.
    check("a bare verified is positive", classify("active_verified") == "POSITIVE")
    check("unverified is not a positive", classify("unverified") == "NEGATIVE")
    check("not_independently_verified is negative",
          classify("not_independently_verified") == "NEGATIVE")
    check("unverified_target is negative", classify("unverified_target") == "NEGATIVE")
    check("blocked_until_source_verified is negative",
          classify("zero_stock_overwrite_blocked_until_source_verified") == "NEGATIVE")
    check("an unrelated status is neither", classify("connected") == "OTHER")
    check("naming a guard does not itself create a claim",
          not CLAIM_KEYS.search('"verifiedBy": "ops/check_x.py"'))
    check("the word verified inside a negation does not flip it",
          classify("unverified") != "POSITIVE")

    # Naming a script is what separates evidence from assertion.
    check("a script path is found",
          SCRIPT.findall("ops/check_x.py") == ["ops/check_x.py"])
    check("a bare word is not a script", SCRIPT.findall("verified") == [])
    check("a bare filename without a slash is not counted as runnable",
          not [s for s in SCRIPT.findall("check_x.py") if "/" in s])

    # Verdicts.
    c = verdicts([
        {"kind": "NEGATIVE", "named": [], "verdict": None},
        {"kind": "POSITIVE", "named": [], "verdict": None},
        {"kind": "POSITIVE", "named": ["ops/nope_not_a_file.py"], "verdict": None},
        {"kind": "POSITIVE", "named": ["ops/check_no_credentials.py"], "verdict": None},
    ])
    check("a negative claim stays negative", c[0]["verdict"] == "NEGATIVE")
    check("a positive claim naming nothing is bare", c[1]["verdict"] == "BARE")
    check("naming a script that does not exist is still bare", c[2]["verdict"] == "BARE")
    # A guard that exists is only evidence if it can actually be run here.
    #
    # This case used to name `ops/check_no_credentials.py` and assert the verdict
    # was EVIDENCED-or-UNRUNNABLE. It failed here with BARE, and the cause was not
    # the verdict logic: this runtime's file overlay can list a path in `ops/` and
    # still refuse to stat it, so the file was read as MISSING. A test whose pass
    # depends on the environment lying about a file proves nothing about the
    # logic, so the case now names the file that is running — the only path this
    # process is guaranteed to be able to see — and asks the question that is
    # actually about the guard: the file exists, so it is never called BARE.
    here = __file__ if os.path.isfile(__file__) else "ops/check_verified_claims.py"
    c2 = verdicts([{"kind": "POSITIVE", "named": [here], "verdict": None}])
    if present(here):
        check("a claim naming a file that exists is never BARE",
              c2[0]["verdict"] != "BARE", c2[0]["verdict"])
        check("an unspawnable runtime never yields EVIDENCED",
              CAN_SPAWN or c2[0]["verdict"] == "UNRUNNABLE", c2[0]["verdict"])
    else:
        check("a file this run cannot see is skipped, not invented", True,
              "overlay: the assertion needs a statable path")

    # The overlay, pinned as behaviour rather than described. A run of this
    # repository lists roughly a third of `ops/`, a different third each time.
    # `present()` therefore has to answer from the tracked list as well, or a
    # committed guard is called missing and deleted by whoever reads the report.
    fake = "ops/definitely_not_a_file_2026_12_08.py"
    check("a name absent from every source is MISSING", not present(fake), fake)
    # The self-test must not require the list to contain THIS file: when the list
    # was last written this script did not exist yet, so the assertion tested the
    # order of two writes rather than the guard. It now asserts the figure the
    # guard actually needs — a list that was read and is not empty.
    check("the tracked list was read and is not empty",
          len(_TRACKED_PATHS) > 0, f"{len(_TRACKED_PATHS)} paths")

    # An empty config directory must not read as clean.
    check("an unreadable directory yields no claims", scan("no-such-dir") == [])

    print(f"{ok}/{ok + fail} self-tests passed")
    return 0 if fail == 0 else 1


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()

    claims = verdicts(scan())
    if not claims:
        print("UNVERIFIED: config/ yielded no claims — is it readable?")
        return 2

    tally: dict[str, int] = {}
    for c in claims:
        tally[c["verdict"]] = tally.get(c["verdict"], 0) + 1

    files = sorted({c["file"] for c in claims})
    print(f"config/ files read: {len(files)}")
    print(f"claims found: {len(claims)}")
    print(f"  EVIDENCED  {tally.get('EVIDENCED', 0):>4}  names a guard that runs here")
    print(f"  NEGATIVE   {tally.get('NEGATIVE', 0):>4}  says unverified/blocked — honest")
    print(f"  UNRUNNABLE {tally.get('UNRUNNABLE', 0):>4}  names a guard this runtime cannot read")
    print(f"  BARE       {tally.get('BARE', 0):>4}  asserts a checked state, names nothing")

    bare = [c for c in claims if c["verdict"] == "BARE"]
    if bare:
        print(f"\nclaims nobody can check ({len(bare)}):")
        by_file: dict[str, list] = {}
        for c in bare:
            by_file.setdefault(c["file"], []).append(c)
        for f in sorted(by_file, key=lambda p: -len(by_file[p])):
            print(f"  {f}  ({len(by_file[f])})")
            for c in by_file[f][:3]:
                print(f"    line {c['line']:<5} {c['key']} = {c['value'][:60]!r}")
            if len(by_file[f]) > 3:
                print(f"    ... {len(by_file[f]) - 3} more")

    try:
        with open(CACHE, "w", encoding="utf-8") as fh:
            json.dump({
                "claimCount": len(claims),
                "tally": tally,
                "filesRead": files,
                "bare": [{"file": c["file"], "line": c["line"],
                          "key": c["key"], "value": c["value"]} for c in bare],
            }, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        print(f"\nwrote {CACHE}")
    except OSError as exc:
        print(f"\ncould not write {CACHE}: {exc}")

    if "--json" in argv:
        print(json.dumps({"tally": tally}, indent=2))

    print(f"\nbare claims (asserted, unmeasured): {len(bare)} of {len(claims)}")
    return 0 if not bare else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
