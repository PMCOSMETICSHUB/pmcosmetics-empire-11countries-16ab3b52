#!/usr/bin/env python3
"""A "verified" claim must name a guard that exists, or it is just text.

`docs/VERIFIED-CLAIMS-AUDIT-AR.md` counted 224 strings containing "verified" in
21 different spellings, of which two named something runnable. A claim nothing
can evaluate is not a claim; it is a sentence in a JSON file that later gets
quoted as proof. This guard reads the claim-bearing config files and classifies
every claim object three ways:

  RUNNABLE  verifiedBy names a script, and that script is in this checkout
  NEGATIVE  the status or the wording is explicitly negative (unverified,
            not_verified, no_public_surface, zero_stock_overwrite_blocked_...)
            — a refusal to claim is honest and needs no guard
  BARE      a claim that says "verified" while naming no guard at all

A fourth outcome is a failure: `verifiedBy` naming a file that is not here, which
is the worst of the three because it reads as evidence and cannot be run.

The reason this matters and is not pedantry: the audit found
`liveSurfaceConformance` saying `nonConformantSurfaces: 2, take_app_store` in the
same object that claimed `takeAppRouting: true`. Nothing noticed, because nothing
could run it.

    python3 ops/check_verified_claims.py
    python3 ops/check_verified_claims.py --self-test
    python3 ops/check_verified_claims.py --write   # rewrite the evidence file
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECORD = ROOT / "config" / "verified-claims.json"

# The files this guard reads are named in the record it maintains, so the set is
# declared once. A file added to config/ is not silently claimed as covered.
DEFAULT_FILES = [
    "config/account-integration-matrix.json",
    "config/canonical-state.json",
    "config/empire-unified-registry.json",
    "config/gmail-registration-hub-2026-10-03.json",
    "config/integration-control-plane-2026-10-03.json",
    "config/live-marketplace-connection-status-2026-10-03.json",
    "config/live-sync-snapshot.json",
    "config/operational-run-status-2026-10-03.json",
    "config/public-links-verified.json",
    "config/release-batch-01-2026-10-05.json",
    "config/store-platform-account-registry.json",
    "config/unified-publication-manifest.json",
    "config/universal-listing-register-2026-10-05.json",
]

PATH_IN_TEXT = re.compile(r"\b((?:ops|scripts|tests)/[A-Za-z0-9_./ -]+\.py)\b")
POSITIVE_STATUS = re.compile(r"(?i)^[a-z0-9_]*(?:^|_)verified(?:_[a-z0-9]+)*$")
NEGATIVE_MARKERS = (
    "unverified", "not_verified", "not_independently_verified",
    "no_public_surface", "zero_stock_overwrite_blocked_until_source_verified",
    "superseded",
)


def _is_negative(status: str) -> bool:
    low = status.lower()
    return any(marker in low for marker in NEGATIVE_MARKERS)


def claim_files() -> list[str]:
    if RECORD.is_file():
        try:
            data = json.loads(RECORD.read_text(encoding="utf-8"))
            named = data.get("filesRead")
            if isinstance(named, list) and named:
                return [str(x) for x in named]
        except (OSError, ValueError):
            pass
    return list(DEFAULT_FILES)


def collect(rel_files: list[str]) -> tuple[list[dict], list[str]]:
    """Every claim object, plus the files that could not be read.

    A claim is an object that either carries a status token with `verified` in it,
    or carries a `verifiedBy` key. Objects, not strings: the audit's 224 was a
    string count and strings do not have an owner you can fix.
    """
    claims: list[dict] = []
    unreadable: list[str] = []
    for rel in rel_files:
        path = ROOT / rel
        if not path.is_file():
            unreadable.append(rel)
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            unreadable.append(rel)
            continue

        def visit(node, trail):
            if isinstance(node, dict):
                status = node.get("status")
                named = node.get("verifiedBy")
                positive = isinstance(status, str) and bool(
                    POSITIVE_STATUS.match(status.strip()))
                if positive or isinstance(named, str):
                    claims.append({
                        "file": rel,
                        "path": "/".join(trail) or "<root>",
                        "status": status if isinstance(status, str) else None,
                        "verifiedBy": named if isinstance(named, str) else None,
                    })
                for key, value in node.items():
                    visit(value, trail + [key])
            elif isinstance(node, list):
                for index, value in enumerate(node):
                    visit(value, trail + [str(index)])

        visit(data, [])
    return claims, unreadable


def classify(claims: list[dict]) -> dict:
    runnable, negative, bare, dangling = [], [], [], []
    for claim in claims:
        status = claim["status"] or ""
        named = claim["verifiedBy"] or ""
        paths = [m.group(1).strip() for m in PATH_IN_TEXT.finditer(named)]
        existing = [p for p in paths if (ROOT / p).is_file()]
        missing = [p for p in paths if not (ROOT / p).is_file()]
        if missing:
            dangling.append(dict(claim, missing=missing))
        elif _is_negative(status):
            negative.append(claim)
        elif existing:
            runnable.append(dict(claim, guard=existing[0]))
        else:
            bare.append(claim)
    return {"runnable": runnable, "negative": negative, "bare": bare,
            "dangling": dangling}


def outcome(claims: list[dict]) -> list[str]:
    """The problems, in the words of the person who has to fix them."""
    grouped = classify(claims)
    problems = []
    for claim in grouped["dangling"]:
        problems.append(
            f"{claim['file']} :: {claim['path']} claims '{claim['status']}' but "
            f"names {', '.join(claim['missing'])}, which is not in this checkout — "
            "evidence that cannot be run is not evidence")
    for claim in grouped["bare"]:
        problems.append(
            f"{claim['file']} :: {claim['path']} claims '{claim['status']}' with no "
            "verifiedBy at all — name the guard or change the status to what is true")
    return problems


def build_record(claims: list[dict], rel_files: list[str]) -> dict:
    grouped = classify(claims)
    return {
        "claimCount": len(claims),
        "tally": {
            "RUNNABLE": len(grouped["runnable"]),
            "NEGATIVE": len(grouped["negative"]),
            "BARE": len(grouped["bare"]),
            "DANGLING": len(grouped["dangling"]),
        },
        "filesRead": rel_files,
        "bare": [{"file": c["file"], "path": c["path"], "status": c["status"]}
                 for c in grouped["bare"]],
        "dangling": [{"file": c["file"], "path": c["path"],
                      "missing": c["missing"]} for c in grouped["dangling"]],
        "guardsNamed": sorted({c["guard"] for c in grouped["runnable"]}),
        "rule": ("A claim is an object carrying a status token containing 'verified' "
                 "or a verifiedBy key. RUNNABLE names a guard present in this "
                 "checkout; NEGATIVE is an explicit refusal to claim; BARE claims "
                 "verification with no guard; DANGLING names a guard that is absent "
                 "and fails the build."),
    }


def self_test() -> int:
    files = claim_files()
    claims, unreadable = collect(files)
    if unreadable:
        print("FAIL: cannot test against a set it cannot read:", unreadable)
        return 1
    if outcome(claims):
        print("FAIL: the tree already has bad claims — fix them first:")
        for p in outcome(claims):
            print("  -", p[:150])
        return 1

    ok = fail = 0

    def check(name, condition, detail=""):
        nonlocal ok, fail
        if condition:
            ok += 1
            print(f"  PASS  {name}")
        else:
            fail += 1
            print(f"  FAIL  {name} {detail}")

    print("verified-claims guard — a claim must name something runnable")

    check("the claim files were read", len(files) >= 10, str(len(files)))
    check("claims were found", len(claims) > 10, str(len(claims)))
    grouped = classify(claims)
    check("some claim names a real guard", len(grouped["runnable"]) > 0,
          str(len(grouped["runnable"])))
    check("some claim is an honest refusal", len(grouped["negative"]) > 0,
          str(len(grouped["negative"])))

    bad_guard = classify([{"file": "x", "path": "p", "status": "connected_verified",
                           "verifiedBy": "ops/definitely_not_here.py"}])
    check("a claim naming an absent guard is caught", len(bad_guard["dangling"]) == 1,
          str(bad_guard))
    no_guard = classify([{"file": "x", "path": "p", "status": "connected_verified",
                          "verifiedBy": None}])
    check("a positive claim with no guard is caught", len(no_guard["bare"]) == 1,
          str(no_guard))
    good = classify([{"file": "x", "path": "p", "status": "connected_verified",
                      "verifiedBy": "ops/repo_scan.py"}])
    check("a claim naming a present guard is accepted", len(good["runnable"]) == 1,
          str(good))
    refuser = classify([{"file": "x", "path": "p",
                         "status": "unverified_no_public_surface",
                         "verifiedBy": None}])
    check("an explicit refusal needs no guard", len(refuser["negative"]) == 1,
          str(refuser))
    check("a dangling claim produces a failure message",
          any("not in this checkout" in m for m in outcome(
              [{"file": "x", "path": "p", "status": "connected_verified",
                "verifiedBy": "ops/definitely_not_here.py"}])))

    for token in ("connected_verified", "connected_verified_via_windsor",
                  "active_verified", "active_verified_with_warning",
                  "connected_chatgpt_verified"):
        check(f"'{token}' is recognised as a positive claim",
              bool(POSITIVE_STATUS.match(token)))
    for token in ("unverified", "not_independently_verified",
                  "unverified_marketplace_target"):
        check(f"'{token}' is refused as a claim, not counted as proof",
              _is_negative(token))

    print()
    if fail:
        print(f"FAIL: {fail} case(s) failed, {ok} passed")
        return 1
    print(f"PASS: {ok} cases hold")
    return 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        code = self_test()
        if code:
            return code

    files = claim_files()
    claims, unreadable = collect(files)
    grouped = classify(claims)

    print("verified-claims guard — every claim names a guard, or admits it has none")
    print("-" * 58)
    print(f"  claim files read : {len(files) - len(unreadable)} of {len(files)}")
    print(f"  claims found     : {len(claims)}")
    print(f"  RUNNABLE         : {len(grouped['runnable'])}")
    print(f"  NEGATIVE         : {len(grouped['negative'])}")
    print(f"  BARE             : {len(grouped['bare'])}")
    print(f"  DANGLING         : {len(grouped['dangling'])}")
    guards = sorted({c["guard"] for c in grouped["runnable"]})
    if guards:
        print(f"  guards named     : {len(guards)}")
        for g in guards:
            print(f"      {g}")
    print()

    if unreadable:
        print("FAIL: a claim file named in config/verified-claims.json is unreadable —")
        print("      an unread file has verified nothing:")
        for rel in unreadable:
            print("  -", rel)
        return 1

    problems = outcome(claims)
    if "--write" in argv:
        record = build_record(claims, files)
        RECORD.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")
        print(f"wrote {RECORD.relative_to(ROOT)} with {record['claimCount']} claims")

    if problems:
        print(f"FAIL: {len(problems)} claim(s) assert verification nothing can run")
        for p in problems:
            print("  -", p)
        return 1

    print("PASS: every claim either names a guard present here or refuses to claim")
    print("NOTE: this proves a guard EXISTS, not that it passed — it says nothing")
    print("      about whether the platform still behaves as the claim says")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
