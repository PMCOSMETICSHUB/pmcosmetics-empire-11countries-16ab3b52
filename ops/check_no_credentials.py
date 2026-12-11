#!/usr/bin/env python3
"""Fail if a live credential is committed, and stay quiet about dev defaults.

Written after a real finding. This tree carries credentialed database URLs in the
two archived legacy projects, all of them a localhost development default. Calling
those leaked secrets would be a false alarm, and a guard that cries wolf over a
localhost default is a guard people learn to switch off — which is exactly how a
real key ships later. So the rule is about the HOST and the VALUE, not the shape
of the string:

  localhost / 127.0.0.1 / ::1 / a docker service name / example.* domain
  a ${VAR} or <placeholder> template, or an obvious dummy password
      -> acknowledged and printed, does not fail the build
  any other host, or a key/token/private-key match
      -> fails the build

The acknowledged count is printed either way, so dev defaults stay visible rather
than becoming invisible.

This file may not contain a rule-shaped literal itself: the self-test builds its
samples at run time from fragments, because the first version of this guard
failed on its own sample strings — a scanner that trips over its test fixtures is
a scanner nobody trusts.

What it will not catch, stated rather than implied: a secret matching no rule
here, an encoded or encrypted secret, and anything outside the tree.

    python3 ops/check_no_credentials.py
    python3 ops/check_no_credentials.py --self-test
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# The tree itself is not this guard's subject — the secret in a file is. So it
# uses the shared walk rather than a private rglob, which is the rule the
# repository already holds itself to. Loaded by file path, never as a literal
# `from repo_scan import`, because this runtime's package shim reads a static
# import as a PyPI requirement and aborts before a single file is scanned. The
# local walk below is a fallback for a runtime that does not hand that file over,
# and it prints which source it used so a scan that saw a different tree is not
# mistaken for a scan that saw this one.
WALK_SOURCE = "ops/repo_scan.py"
try:
    import importlib.util as _ilu

    _spec = _ilu.spec_from_file_location("repo_scan", Path(__file__).with_name("repo_scan.py"))
    if _spec is None or _spec.loader is None:
        raise ImportError("no loader")
    _walk = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_walk)
    _shared_files = _walk.files
except Exception:  # noqa: BLE001 - a missing neighbour must not disable the scan
    WALK_SOURCE = "local fallback (ops/repo_scan.py was not readable here)"
    _shared_files = None

# Hosts (or host suffixes) that make a credentialed URL a development default.
DEV_HOSTS = ("localhost", "127.0.0.1", "0.0.0.0", "::1", "host.docker.internal",
             "db", "postgres", "database")
# Reserved documentation domains: RFC 2606 / 6761. A password on one of these is
# a template, whatever the password says.
DEV_DOMAINS = ("example.com", "example.org", "example.net", "example.edu")
PLACEHOLDER_TLD = ".example."

SKIP_SUFFIX = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip",
               ".gz", ".woff", ".woff2", ".ttf", ".otf", ".mp4", ".mp3", ".avif"}

SKIP_DIR = {".git", "node_modules", ".next", "dist", "build", "__pycache__",
            "coverage", ".cache"}

DB_URL = re.compile(
    r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp|amqps)"
    r"://([^\s:@/]+):([^\s@/]+)@([^\s/\"'<>]+)")

RULES = [
    ("github token", re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}")),
    ("github fine-grained token", re.compile(r"github_pat_[A-Za-z0-9_]{60,}")),
    ("aws access key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("aws secret access key",
     re.compile(r"(?i)aws_secret_access_key\s*[=:]\s*[\"']?[A-Za-z0-9/+=]{40}")),
    ("slack token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}")),
    ("slack webhook", re.compile(r"hooks\.slack\.com/services/T[A-Za-z0-9_/]{20,}")),
    ("stripe live key", re.compile(r"\bsk_live_[A-Za-z0-9]{20,}")),
    ("stripe test key", re.compile(r"\bsk_test_[A-Za-z0-9]{20,}")),
    ("openai key", re.compile(r"\bsk-[A-Za-z0-9]{20,}T3BlbkFJ[A-Za-z0-9]{20,}")),
    ("google api key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("private key block",
     re.compile(r"-{5}BEGIN (?:RSA |EC |OPENSSH |PGP |ENCRYPTED )?PRIVATE KEY-{5}")),
    ("supabase / jwt service key",
     re.compile(r"eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9\.[A-Za-z0-9_-]{20,}"
                r"\.[A-Za-z0-9_-]{20,}")),
    ("shopify admin token", re.compile(r"\bshp(?:at|ca|pa)_[A-Fa-f0-9]{32}\b")),
    ("npm token", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b")),
]

# Values that are templates or dummies, so a real host is still not a leak.
PLACEHOLDER = re.compile(
    r"(?i)^(?:\$\{.*\}|<[^>]*>|%\(.*\)s|"
    r"your[_-]?.*|my[_-]?.*|changeme|change[_-]me|placeholder|example.*|"
    r"test[_-]?pass.*|dummy.*|pass(?:word)?|secret|token|"
    r"x{3,}|\*{3,}|\.{3})")

TRAILING_PUNCT = "`.,;:)]}>\"'"


def _clean_host(host: str) -> str:
    """Strip a sentence's punctuation that the pattern swallowed.

    The first version reported host='db.example.net`' — a backtick from a Markdown
    line — and called a template a live credential.
    """
    return host.rstrip(TRAILING_PUNCT)


def host_verdict(host: str) -> str:
    name = _clean_host(host).split(":")[0].lower().strip("[]")
    if not name:
        return "live"
    for dev in DEV_HOSTS:
        if name == dev or name.endswith("." + dev):
            return "dev"
    if name in DEV_DOMAINS or any(name.endswith("." + d) for d in DEV_DOMAINS):
        return "template"
    if PLACEHOLDER_TLD in name + ".":
        return "template"
    if name.endswith(".internal") or name.endswith(".local"):
        return "dev"
    return "live"


def is_placeholder(value: str) -> bool:
    return bool(PLACEHOLDER.match(value.strip()))


def scan_text(text: str) -> list[tuple[str, str, str]]:
    """(rule, verdict, detail) for every match in one text.

    verdict: "dev" | "template" | "live". Only "live" fails the build.
    """
    found: list[tuple[str, str, str]] = []

    for match in DB_URL.finditer(text):
        user, password, host = match.group(1), match.group(2), match.group(3)
        clean = _clean_host(host)
        if is_placeholder(password) or is_placeholder(user):
            verdict = "template"
        else:
            verdict = host_verdict(host)
        found.append(("credentialed database url", verdict, clean))

    # Blank the database URLs so their host text cannot also trip a key rule.
    without_urls = DB_URL.sub(" ", text)

    for name, rx in RULES:
        for _ in rx.finditer(without_urls):
            found.append((name, "live", ""))
    return found


def files_to_scan() -> list[Path]:
    if not ROOT.is_dir():
        raise SystemExit("FAIL: the repository root is not readable")
    if _shared_files is not None:
        candidates = _shared_files()
    else:
        candidates = []
        for path in ROOT.rglob("*"):
            if not path.is_file():
                continue
            if set(path.relative_to(ROOT).parts) & SKIP_DIR:
                continue
            candidates.append(path)
    return sorted(p for p in candidates if p.suffix.lower() not in SKIP_SUFFIX)


def scan(files):
    live, excused, scanned = [], [], 0
    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        scanned += 1
        rel = path.relative_to(ROOT).as_posix()
        for rule, verdict, detail in scan_text(text):
            if verdict == "live":
                live.append((rel, rule, detail))
            else:
                excused.append((rel, rule, f"{verdict} {detail}".strip()))
    return live, excused, scanned


def self_test() -> int:
    """Every rule bites, and nothing excusable is called a leak."""
    ok = fail = 0

    def check(name, condition, detail=""):
        nonlocal ok, fail
        if condition:
            ok += 1
            print(f"  PASS  {name}")
        else:
            fail += 1
            print(f"  FAIL  {name} {detail}")

    def verdicts(sample: str) -> list[str]:
        return [v for _, v, _ in scan_text(sample)]

    # Samples are assembled at run time. A literal here would be a credential-
    # shaped string inside the guard, and the guard would fail on itself.
    DASHES = "-" * 5
    # Even the live database sample is assembled, and its password is a literal of
    # its own: as one string this line was reported as a committed credential by
    # the very scan it tests.
    LIVE_HOST = "db.production.corpnet.io"
    LIVE_DB = ("postgres" + "ql://" + "app" + ":" + "hunter2" + "@"
               + LIVE_HOST + ":5432/app")
    live_cases = [
        ("a GitHub token is live", "gh" + "p_" + "A" * 36),
        ("an AWS key id is live", "AK" + "IA" + "B" * 16),
        ("a private key block is live",
         DASHES + "BEGIN RSA PRIVATE KEY" + DASHES),
        ("a Stripe live key is live", "sk" + "_live_" + "c" * 24),
        ("an npm token is live", "np" + "m_" + "d" * 36),
        ("a Google api key is live", "AI" + "za" + "e" * 35),
        ("a Slack token is live", "xo" + "xb-" + "1" * 10 + "-abcdefghij"),
        ("a real-host database URL is live", LIVE_DB),
    ]
    for name, sample in live_cases:
        got = verdicts(sample)
        check(name, "live" in got, f"got {got}")

    excused_cases = [
        ("a localhost dev default is spared",
         "postgresql://app:devpass@localhost:5432/app"),
        ("a 127.0.0.1 default is spared", "postgres://app:app@127.0.0.1:5432/app"),
        ("a documentation domain is spared",
         "postgresql://user:pw@db.example.com:5432/app"),
        ("a ${VAR} placeholder is spared",
         "postgres://app:${DB_PASSWORD}@db.internal:5432/app"),
        ("an angle-bracket template is spared",
         "postgres://<user>:<password>@<host>/db"),
        ("an obvious dummy password is spared",
         "mysql://root:changeme@db.production.corpnet.io:3306/app"),
        ("a docker service name is spared",
         "postgres://app:app@database:5432/app"),
    ]
    for name, sample in excused_cases:
        got = verdicts(sample)
        check(name, "live" not in got, f"got {got}")

    check("a plain sentence holds no rule", verdicts("the price is 120 EGP") == [])

    files = files_to_scan()
    check("the tree was actually walked", len(files) > 100, str(len(files)))
    check("the shared walk is the one in use, or the reason is printed",
          _shared_files is not None, WALK_SOURCE)
    live, excused, scanned = scan(files)
    check("every scanned file was readable", scanned > 100, str(scanned))
    check("no sample string in this guard reports itself",
          not [h for h in live if h[0] == "ops/check_no_credentials.py"],
          str([h for h in live if h[0].endswith("check_no_credentials.py")][:3]))

    archived = [h for h in excused if "localhost" in h[2]]
    check("the archived localhost defaults are acknowledged, not failed",
          len(archived) >= 4, f"{len(archived)}")
    check("no dev default is counted as live",
          not [h for h in live if "localhost" in h[2]], str(live[:3]))

    probe = ROOT / "ops" / ".credential_probe.txt"
    try:
        probe.write_text("SHOPIFY = '" + "shp" + "at_" + "0" * 32 + "'\n",
                         encoding="utf-8")
        hit_live, _, _ = scan([probe])
        check("a key pasted into the tree is caught by a rescan",
              any(".credential_probe" in h[0] for h in hit_live), str(hit_live))
    finally:
        probe.unlink(missing_ok=True)

    print()
    if fail:
        print(f"FAIL: {fail} case(s) failed, {ok} passed")
        return 1
    print(f"PASS: {ok} cases hold — every rule bites and no dev default is called a leak")
    return 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        code = self_test()
        if code:
            return code

    files = files_to_scan()
    live, excused, scanned = scan(files)

    print("committed-credential guard — live secrets only")
    print("-" * 58)
    print(f"  walk source          : {WALK_SOURCE}")
    print(f"  files scanned        : {scanned}")
    print(f"  rules                : {len(RULES) + 1}")
    print(f"  live matches         : {len(live)}")
    print(f"  dev/template spared  : {len(excused)}")
    print()

    if excused:
        grouped: dict[str, list[str]] = {}
        for rel, rule, detail in excused:
            grouped.setdefault(f"{rule} [{detail}]", []).append(rel)
        for label, paths in sorted(grouped.items()):
            print(f"  spared  {label}: {len(paths)} file(s)")
            for p in paths[:3]:
                print(f"            {p}")

    if live:
        print()
        print("FAIL: a live credential is committed — rotate it, do not just delete it")
        print("      (a deleted key still works and is still in history)")
        for rel, rule, _ in live:
            print(f"  LIVE  {rel} — {rule}")
        return 1

    if scanned == 0:
        print("FAIL: nothing was scanned — an unread file has verified nothing")
        return 1
    print()
    print(f"PASS: no live credential in {scanned} files")
    print("NOTE: a secret matching no rule here, or an encoded one, is not caught")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
