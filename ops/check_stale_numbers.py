#!/usr/bin/env python3
"""Catch a stale estate number in prose, before it becomes a decision.

Self-contained on purpose. Four numbers about the same estate went wrong the same
way in three days:

  34 readable / 12 unreadable      the 12 were the failures; 22 were never re-asked
  "8 identical copies" (Siri)      only 2 were readable; the rest never opened
  "7 identical copies" (Swift)     only 5 were readable
  "19 duplicates"                  5 were readable; 14 were inferred from a name

Each survived because a document, a ledger or a guard repeated a number that was
true on the day it was typed. Prose has no compiler.

This file previously sat beside a test that loaded it by path, and a sandbox that
was intermittently blind to a sibling file it had just written made the test
unrunnable. So the guard carries its own negative tests: `--self-test` builds a
scratch tree in memory and checks both directions. A guard that only ever sees a
correct repository proves nothing, and a guard whose tests cannot run at all
proves less.

    python3 ops/check_stale_numbers.py
    python3 ops/check_stale_numbers.py --json
    python3 ops/check_stale_numbers.py --self-test

Exit 0 when no stale figure is asserted, 1 when one is found or a self-test fails.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OBSERVATION = ROOT / "config" / "estate-observation-2026-12-08.json"

STALE = [
    {
        "label": "12 unreadable / 12 imported folders",
        "figure": "12",
        "near": ("unreadable", "imported folder", "محجوب", "غير مقروء", "مجلدات لم تُفتح"),
        "truth": "26 unreadable folders (measured on all 46 entries)",
    },
    {
        "label": "34 readable entries",
        "figure": "34",
        "near": ("readable", "مقروء", "مقروءة"),
        "truth": "20 readable entries",
    },
    {
        "label": "19 duplicates",
        "figure": "19",
        "near": ("duplicate", "مكرر", "مكرّرة", "نسخة"),
        "truth": "5 readable duplicate-imports",
    },
    {
        "label": "8 identical Siri copies",
        "figure": "8",
        "near": ("identical cop", "نسخ متطابقة"),
        "truth": "2 readable copies of the Siri gateway",
    },
]

# A retraction is written differently in every language, and a guard that knows
# only English silently passes every Arabic retraction as an assertion.
RETRACTION_WORDS = (
    "was", "were", "said", "says", "correct", "earlier", "wrong", "used to",
    "claim", "mistake", "instead of", "not the", "rather than",
    "كان", "كانت", "غلط", "قلت", "قال", "يقول", "ادعى", "ادّعى", "سابق",
    "صح", "تصحيح", "الأقدم", "السابقة", "بدلًا", "بينما", "الحقيقة",
)

SKIP_DIRS = {".git", "node_modules", "dist", "build", "archive", "tmpcheck"}

# A figure only counts as a stale estate figure when the line is about the estate.
# The same digits appear in unrelated sentences that are perfectly true.
ESTATE_WORDS = (
    "estate", "repository", "repositor", "folder", "import", "census", "entry",
    "entries", "copies", "copy",
    "مستودع", "مجلد", "حصر", "أملاك", "عنصر", "عناصر", "مستورد", "نسخ", "نسخة",
)
# A superseded record is history: its figures were measured on its own day, and
# editing it would destroy the only evidence of what the estate looked like then.
SUPERSEDED = {"config/estate-snapshot-2026-11-29.json"}
SUFFIXES = {".md", ".json"}

_COMPILED = [(item, re.compile(item["figure"])) for item in STALE]


def _asserts_stale(line: str) -> list[dict]:
    """Which stale figures this line asserts as current. Empty means clean.

    Three bugs lived in earlier versions of this check, and one Arabic sentence
    found all of them:

        المجلدات المحجوبة 12 مجلدًا فقط.

      1. `\\b12\\b` never fires, because Python's word boundary treats Arabic
         letters as word characters and there is no boundary beside the digits.
         The entire English suite passed while this was broken.
      2. Requiring "no digit either side" fixed (1) but not the real problem: in
         Arabic the noun comes BEFORE the number. المحجوبة sits to the left of 12.
      3. Searching only the text after the digits therefore matched nothing, and
         the guard passed the sentence.

    So position is no longer inferred. The line is stale when it carries a stale
    figure AND one of that figure's own words, anywhere on the line, in any
    script. That is the smallest rule that is true in both languages, and the
    test cases below exist to keep it from regressing to a cleverer wrong one.
    """
    found = []
    # Paths and filenames are removed before the figure is hunted. A date inside
    # a file name — config/estate-census-2026-12-08.json — contains "12", and the
    # guard flagged a correct row because of two characters of a filename. That is
    # the same class of mistake as everything else here: matching the shape of a
    # number instead of reading what the sentence says.
    subject = re.sub(r"`[^`]*`", " ", line)          # inline code / paths
    # A filename needs a path-ish shape: a slash, or a known config directory.
    # The loose rule stripped the quote off "copies" in a JSON string and the
    # self-test caught it — which is the entire reason the self-test exists.
    subject = re.sub(
        r"(?:[\w.-]+/)+[\w.-]+\.(?:json|md|py|ts|js)\b", " ", subject
    )
    subject = re.sub(r"\b(?:config|docs|ops|scripts)/[\w./-]+", " ", subject)
    if "~~" in subject:
        return []  # struck-through is a retraction in markdown, in any language
    lowered = subject.lower()
    if any(word in lowered for word in RETRACTION_WORDS):
        return []

    for item in STALE:
        if not re.search(r"(?<!\d)" + item["figure"] + r"(?!\d)", subject):
            continue
        if not any(word.lower() in lowered for word in item["near"]):
            continue
        # The figure must also sit in an ESTATE sentence. Without this the guard
        # flags honest prose that happens to contain the number: "19 platform
        # names, 11 of them not sales channels" is a different fact from "19
        # duplicate imports", and punishing it teaches people to delete correct
        # sentences to get a green build.
        if not any(word in lowered for word in ESTATE_WORDS):
            continue
        found.append(item)
    return found


def scan_text(name: str, text: str) -> list[str]:
    """Problems in one file's text. Pure: the whole testable core is here."""
    problems = []
    for number, line in enumerate(text.splitlines(), start=1):
        for item in _asserts_stale(line):
            problems.append(
                f"{name}:{number}: asserts {item['label']!r} but the measurement "
                f"says {item['truth']} — retract it or re-measure"
            )
    return problems


def scan_tree(root: Path) -> tuple[list[str], int]:
    problems: list[str] = []
    seen = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix not in SUFFIXES:
            continue
        relative = path.relative_to(root)
        if set(relative.parts) & SKIP_DIRS:
            continue
        if str(relative) in SUPERSEDED:
            continue
        seen += 1
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        problems.extend(scan_text(str(relative), text))
    return problems, seen


# --- self-test ---------------------------------------------------------------
# Includes the cases a guard like this fails in the WRONG direction: punishing a
# correction is how the correction gets deleted to get a green build.

SELF_TEST_CASES = [
    # (name, text, should_be_clean)
    ("an old unreadable count asserted as current",
     "There are 12 unreadable folders today.\n", False),
    ("an old readable count asserted as current",
     "The estate holds 34 readable entries.\n", False),
    ("the old duplicate count asserted as current",
     "The estate accumulated 19 duplicates.\n", False),
    ("the old Siri copy count asserted as current",
     '{"why": "there are 8 identical copies of the gateway"}\n', False),
    ("an Arabic line asserting the old unreadable count",
     "المجلدات المحجوبة 12 مجلدًا فقط.\n", False),
    ("an English retraction",
     "This said 12 unreadable folders. The measurement says 26.\n", True),
    ("an Arabic retraction",
     "كان مكتوبًا 12 مجلدًا محجوبًا، والقياس يقول 26.\n", True),
    ("a struck-through figure in a comparison table",
     "| ~~34 readable~~ | 20 readable |\n", True),
    ("the corrected figure on its own",
     "There are 26 unreadable folders.\n", True),
    ("the corrected duplicate count on its own",
     "Five readable duplicates remain.\n", True),
]


def self_test() -> int:
    print("stale-number guard — self-test")
    print("-" * 58)
    failures = 0
    for name, text, expected_clean in SELF_TEST_CASES:
        problems = scan_text("<case>", text)
        ok = (not problems) if expected_clean else bool(problems)
        if not ok:
            failures += 1
            direction = "missed a stale figure" if expected_clean else "flagged a correction"
            print(f"[FAIL] {name} — {direction}")
        else:
            print(f"[PASS] {name}")
    total = len(SELF_TEST_CASES)
    print()
    print(f"{total - failures}/{total} cases behaved as expected")
    return 1 if failures else 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()

    if not OBSERVATION.exists():
        print(f"FAIL {OBSERVATION.relative_to(ROOT)} is missing — nothing to hold numbers against")
        return 1

    problems, scanned = scan_tree(ROOT)

    if "--json" in argv:
        print(json.dumps({"ok": not problems, "problems": problems, "filesScanned": scanned},
                         ensure_ascii=False, indent=2))
        return 1 if problems else 0

    print("stale estate numbers in prose")
    print("-" * 58)
    print(f"{scanned} markdown/config files read, {len(STALE)} known-wrong figures hunted")
    if problems:
        for problem in problems:
            print(f"[FAIL] {problem}")
        print(f"\n{len(problems)} stale figure(s) asserted as current")
        return 1
    print("[PASS] no stale estate figure is asserted as current anywhere")
    print("[PASS] every mention of an old figure is a line that retracts it")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
