#!/usr/bin/env python3
"""Fail if a live-looking credential is committed anywhere in the repository.

Why this exists
---------------
Four OpenAI keys and a set of Vercel recovery codes were found sitting in a
Downloads folder. They were never committed — but nothing was checking. This
repository is public on GitHub, so the day one key is pasted into a script, an
example or a config file it is scraped within minutes. A guard is cheaper than
that discovery.

What counts as a leak
---------------------
A credential SHAPE in a text file: an OpenAI project/service/legacy key, a
Supabase service-role JWT, a Shopify token, an AWS access key, a Google API
key, a GitHub token, a Stripe live key, a private-key block, a recovery-code
block. Shapes, not the four known values — unknown keys are the ones that hurt.

What does not
-------------
- A file NAME that mentions a key ("openai-api-key.txt") is a census entry
  saying where a secret lived. That is what the census is for. Only a value is
  a leak.
- Placeholders (`{{OPENAI_API_KEY}}`, `<your-key>`, `sk-...`) are what
  .env.example must contain.

Why bytes and not text
----------------------
The tree holds 33 MB of catalog CSV and reference JSON. Decoding that to str
and running a regex over it took 10–18 s, which is too slow for a check that
sits in the blocking gate. Matching compiled bytes patterns, with a literal
prefix prefilter, needs no decode at all: the same scan finishes in well under
a second and the answer is identical, because every shape this looks for is
ASCII.

    python3 ops/check_no_credentials.py
    python3 ops/check_no_credentials.py --json
    python3 ops/check_no_credentials.py --self-test

Exit 1 on any match. Reads files, writes nothing, no network. Never prints a
secret: a hit is reported as file, line, class and a masked prefix.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Every pattern is a real credential shape, compiled on bytes. `\b` and a
# minimum length keep this from firing on ordinary prose or a short id.
PATTERN_SOURCE: dict[str, str] = {
    "openai-project-key": r"\bsk-proj-[A-Za-z0-9_\-]{40,}",
    "openai-service-key": r"\bsk-svcacct-[A-Za-z0-9_\-]{40,}",
    "openai-legacy-key": r"\bsk-[A-Za-z0-9]{40,}\b",
    "supabase-service-role-jwt": r"\beyJ[A-Za-z0-9_\-]{20,}\.eyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{20,}",
    "shopify-token": r"\bshp(?:at|ca|pa)_[a-f0-9]{32}\b",
    "aws-access-key": r"\bAKIA[0-9A-Z]{16}\b",
    "google-api-key": r"\bAIza[0-9A-Za-z_\-]{35}\b",
    "github-token": r"\bgh[pousr]_[A-Za-z0-9]{36,}\b",
    "slack-token": r"\bxox[baprs]-[A-Za-z0-9\-]{10,}",
    "private-key-block": r"-----BEGIN (?:RSA |EC |OPENSSH |PGP )?PRIVATE KEY-----",
    "stripe-live-key": r"\b(?:sk|rk)_live_[A-Za-z0-9]{20,}",
}

# A recovery-code block is a credential only when the codes follow the phrase.
VERCEL_RECOVERY = r"recovery codes?\s*[:\-]?\s*\n\s*[a-z0-9]{5}-[a-z0-9]{5}"

# One pass, one pattern, a named group per class: a match is attributed by its
# group name, so the classes stay separate in the report while each file is
# touched once. Group names cannot contain '-', so the mapping is explicit.
GROUP_CLASS: dict[str, str] = {name.replace("-", "_"): name for name in PATTERN_SOURCE}
GROUP_CLASS["vercel_recovery_codes"] = "vercel-recovery-codes"

COMBINED = re.compile(
    b"|".join(
        [("(?P<%s>%s)" % (name.replace("-", "_"), src)).encode() for name, src in PATTERN_SOURCE.items()]
        + [("(?P<vercel_recovery_codes>%s)" % VERCEL_RECOVERY).encode()]
    )
)

# Which needles each class needs before its pattern is worth running. This is how
# a 4 MB catalog of skin-care products avoids eleven regexes: if the file holds
# no `sk-proj-`, that pattern cannot match, so it is not run. A needle must be a
# prefix that only a credential can contain — `gh` matched "light" and "high"
# in every file, which re-ran the whole pattern set over 30 MB for nothing.
CLASS_NEEDLES: dict[str, tuple[bytes, ...]] = {
    "openai-project-key": (b"sk-proj-",),
    "openai-service-key": (b"sk-svcacct-",),
    "openai-legacy-key": (b"sk-",),
    "supabase-service-role-jwt": (b"eyJ",),
    "shopify-token": (b"shpat_", b"shpca_", b"shppa_"),
    "aws-access-key": (b"AKIA",),
    "google-api-key": (b"AIza",),
    "github-token": (b"ghp_", b"gho_", b"ghu_", b"ghs_", b"ghr_"),
    "slack-token": (b"xox",),
    "private-key-block": (b"PRIVATE KEY",),
    "stripe-live-key": (b"sk_live_", b"rk_live_"),
    "vercel-recovery-codes": (b"recovery code",),
}

# A byte prefilter cannot be a bare "sk-": it matches "skin-care" and "mask-"
# in tens of megabytes of catalog data. Legacy OpenAI keys are found by hand
# instead — find "sk-", then demand 40 alphanumerics after it — which is pure
# byte work and stays fast on a large file.
LEGACY = re.compile(rb"\bsk-[A-Za-z0-9]{40,}\b")

# A placeholder is what .env.example is supposed to hold.
PLACEHOLDER = re.compile(
    rb"\{\{[A-Z0-9_]+\}\}|<[A-Za-z0-9_\-]+>|\bYOUR[_-][A-Z0-9_]+\b|\bx{8,}\b|sk-\.\.\.|\.\.\."
)

# Literal prefixes every shape must contain. One `in` test per prefix skips the
# expensive regex for almost every file. A bare "sk-" is NOT a useful needle: it
# matches "skin-care" and "mask-" in 30 MB of catalog data, which cost 7 s of
# regex on files that cannot hold a key. Prose needs the real OpenAI prefixes.
NEEDLES: tuple[bytes, ...] = tuple(
    needle for needles in CLASS_NEEDLES.values() for needle in needles
)

SKIP_DIRS = {".git", "node_modules", "dist", "build", ".devcontainer", "__pycache__"}

TEXT_SUFFIXES = {
    ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".json", ".md", ".txt",
    ".yml", ".yaml", ".toml", ".sh", ".bash", ".html", ".css", ".sql", ".swift",
    ".kt", ".csv", ".xml", ".plist", ".cfg", ".ini", ".env", ".example", ".svg",
}

MAX_BYTES = 4_000_000


def mask(value: bytes) -> str:
    """Enough to find the file, not enough to use the key."""
    if len(value) <= 8:
        return "…"
    shown = value[:7].decode("ascii", errors="replace")
    tail = value[-2:].decode("ascii", errors="replace")
    return f"{shown}…{tail} ({len(value)} chars)"


def scan_bytes(raw: bytes, relative: str) -> list[dict]:
    present = {needle for needle in NEEDLES if needle in raw}
    if not present:
        return []

    hits: list[dict] = []
    # "sk-" alone means only the legacy key is possible. Everything else needs
    # its own prefix, so the file is matched against exactly the patterns that
    # could apply rather than all of them.
    legacy_only = present == {b"sk-"}
    active = [
        name for name in PATTERN_SOURCE
        if any(needle in present for needle in CLASS_NEEDLES[name])
        and not (legacy_only and name != "openai-legacy-key")
    ]
    if legacy_only:
        for match in LEGACY.finditer(raw):
            value = match.group(0)
            if PLACEHOLDER.search(value):
                continue
            hits.append({
                "file": relative,
                "line": raw.count(b"\n", 0, match.start()) + 1,
                "class": "openai-legacy-key",
                "masked": mask(value),
            })
        return hits

    wanted = set(active) | (
        {"vercel-recovery-codes"}
        if any(n in present for n in CLASS_NEEDLES["vercel-recovery-codes"]) else set()
    )
    if not wanted:
        return []

    for match in COMBINED.finditer(raw):
        name = GROUP_CLASS.get(match.lastgroup or "")
        if name is None or name not in wanted:
            continue
        value = match.group(0)
        # A placeholder inside a match is a template, not a leak. Testing the
        # match beats rewriting the whole file, which on a 4 MB CSV cost more
        # than everything else in this guard put together.
        if PLACEHOLDER.search(value):
            continue
        hits.append({
            "file": relative,
            "line": raw.count(b"\n", 0, match.start()) + 1,
            "class": name,
            "masked": "recovery-code block" if name == "vercel-recovery-codes" else mask(value),
        })
    return hits


# The self-test calls the same scanner with a str, because a test fixture is
# easier to read as text than as bytes.
def scan_text(text: str, relative: str) -> list[dict]:
    return scan_bytes(text.encode("utf-8"), relative)


def walk(root: Path) -> list[Path]:
    out: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if set(path.relative_to(root).parts) & SKIP_DIRS:
            continue
        suffix = path.suffix.lower()
        if suffix not in TEXT_SUFFIXES and path.name not in {".env.example", ".gitignore"}:
            if suffix:
                continue
        try:
            if path.stat().st_size > MAX_BYTES:
                continue
        except OSError:
            continue
        out.append(path)
    return out


def check(root: Path = ROOT) -> tuple[list[dict], int]:
    hits: list[dict] = []
    files = walk(root)
    for path in files:
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        hits.extend(scan_bytes(raw, path.relative_to(root).as_posix()))
    return hits, len(files)


# A test fixture must not itself look like the thing it detects, or the guard
# flags its own source — the same trap a literal test phone number set for the
# stray-number scan. Building it from parts keeps the shape out of this file.
PRIVATE_KEY_HEADER = "-----\x42EGIN RSA " + "PRIVATE KEY" + "-----"
STRIPE_LIVE = "sk_" + "live_"


def self_test() -> int:
    rounds: list[tuple[str, bool, str]] = []

    def case(name: str, ok: bool, detail: str = "") -> None:
        rounds.append((name, ok, detail))

    # A real OpenAI project key shape must fire.
    fake = "sk-proj-" + "A1b2C3d4" * 6
    case("an OpenAI project key is caught",
         any(h["class"] == "openai-project-key" for h in scan_text(fake, "x.py")),
         "sk-proj-… caught")

    case("an OpenAI legacy key is caught",
         any(h["class"] == "openai-legacy-key" for h in scan_text("sk-" + "a9B8" * 12, "x.py")))

    case("a Supabase service-role JWT is caught",
         any(h["class"] == "supabase-service-role-jwt"
             for h in scan_text("eyJ" + "a" * 24 + ".eyJ" + "b" * 24 + "." + "c" * 24, "x.ts")))

    case("an AWS access key is caught",
         any(h["class"] == "aws-access-key" for h in scan_text("AKIA" + "Q" * 16, "x.py")))

    case("a GitHub token is caught",
         any(h["class"] == "github-token" for h in scan_text("ghp_" + "a" * 36, "x.js")))

    case("a private key block is caught",
         any(h["class"] == "private-key-block"
             for h in scan_text(PRIVATE_KEY_HEADER + "\nabc", "id_rsa")))

    case("a Stripe live key is caught",
         any(h["class"] == "stripe-live-key" for h in scan_text(STRIPE_LIVE + "9" * 24, "x.ts")))

    # Placeholders in .env.example are exactly what the file is for.
    case("a {{variable}} placeholder is not a leak",
         not scan_text("OPENAI_API_KEY={{OPENAI_API_KEY}}", ".env.example"))
    case("<your-key> placeholder is not a leak",
         not scan_text("OPENAI_API_KEY=<your-key>", ".env.example"))
    case("YOUR_API_KEY placeholder is not a leak",
         not scan_text("key=YOUR_API_KEY_HERE", ".env.example"))

    # Prose and short ids must not fire.
    case("a sentence about keys is not a leak",
         not scan_text("rotate the OpenAI key, then delete the file", "docs/x.md"))
    case("a file name mentioning a key is not a leak",
         not scan_text('{"path": "openai-api-key.txt", "action": "rotate"}', "config/x.json"))
    case("a short sk-like token is not a leak",
         not scan_text("sk-test", "x.py"))

    # The guard must report a line number and a mask, never the value.
    hits = scan_text("line one\n" + fake, "f.py")
    case("the line number is right", hits and hits[0]["line"] == 2, str(hits[0]["line"]) if hits else "")
    case("the secret is masked in the report",
         bool(hits) and fake not in json.dumps(hits, ensure_ascii=False),
         "full key absent from output")

    # The speed came from a byte prefilter, and a prefilter can also be a blind
    # spot. These plant a real key inside text that looks like the catalog data
    # the prefilter skips: skin-care and mask- prose that made a bare "sk-"
    # useless as a needle.
    noise = ('"harness\nskin-care,mask-40ml,night-cream,"' * 4000)
    buried = noise + fake + noise
    case("a project key buried in catalog-like prose is still caught",
         any(h["class"] == "openai-project-key" for h in scan_text(buried, "catalog.csv")),
         f"{len(buried):,} chars")

    legacy_noise = noise + "sk-" + "Aa1Bb2Cc3Dd4Ee5Ff6Gg7Hh8Ii9Jj0" * 2 + "x" + noise
    case("a legacy key buried in catalog-like prose is still caught",
         any(h["class"] == "openai-legacy-key" for h in scan_text(legacy_noise, "catalog.csv")),
         "legacy sk- key found past 100k of skin-care text")

    case("catalog prose alone does not fire", not scan_text(noise, "catalog.csv"),
         "no credential in 200k of product text")

    # And the real tree must be clean, or the guard is worthless.
    real, scanned = check()
    case("the repository as it stands is clean", not real,
         f"{scanned} files scanned" + (f", {len(real)} hit(s)" if real else ""))

    failed = [r for r in rounds if not r[1]]
    for name, ok, detail in rounds:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    print()
    print(f"{len(rounds) - len(failed)}/{len(rounds)} cases behaved as expected")
    return 1 if failed else 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()

    hits, scanned = check()
    if "--json" in argv:
        print(json.dumps(
            {"ok": not hits, "filesScanned": scanned, "hits": hits},
            ensure_ascii=False, indent=2))
    else:
        print("PM COSMETICS HUB — committed-credential scan")
        print("-" * 58)
        print(f"files scanned: {scanned}")
        if hits:
            print(f"[FAIL] {len(hits)} credential-shaped value(s) committed")
            for hit in hits:
                print(f"  {hit['file']}:{hit['line']}  {hit['class']}  {hit['masked']}")
        else:
            print("no value: every hit is a shape, and there are none")

    if not hits:
        if "--json" not in argv:
            print("PASS: no committed credential of any shape")
        return 0
    if "--json" not in argv:
        print("\nrotate each one before removing the file — deleting a committed key "
              "does not un-leak it, because the repository is public.")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
