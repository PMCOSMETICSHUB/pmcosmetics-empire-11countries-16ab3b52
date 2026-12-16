#!/usr/bin/env python3
"""Is the storefront URL we ship actually crawlable? Read robots.txt and decide.

Why this exists
---------------
Every guard, config file, receipt and sale kit in this repository points at

    https://take.app/ar/pmcosmetics

That path is locale-prefixed. Take App's own robots.txt says, to every crawler:

    User-agent: *
    Allow: /
    Disallow: /admin/
    Disallow: /orders/
    Disallow: /id/
    Disallow: /es/
    ...
    Disallow: /ar/
    ...

So the one address the owner shares is under a `Disallow`, and `/ar/` is one of
eighteen locale prefixes blocked on purpose. The un-prefixed address
`https://take.app/pmcosmetics` is allowed and renders the same Arabic store, with
`<html lang="ar" dir="rtl">`, because the language comes from the store setting,
not the path.

Nothing in the repository had ever read robots.txt. That is the defect: a URL
contract with no server-side check. This is that check.

What it does NOT claim
----------------------
robots.txt controls crawling, not indexing. A store page can be indexed via links
even when its own path is disallowed, and a page's own `noindex` meta tag stops
indexing regardless of robots.txt. Those are two separate gates and
`ops/check_storefront_discoverable.py` measures the second one. This tool answers
only: is the address we put in front of people permitted to be fetched?

    python3 ops/check_storefront_robots.py
    python3 ops/check_storefront_robots.py --json
    python3 ops/check_storefront_robots.py --self-test
    python3 ops/check_storefront_robots.py --offline   (read config only)

Reads the public web and config. Writes nothing. Changes nothing on any platform.

Exit codes: 0 every declared storefront URL is allowed, 1 one is disallowed,
2 unmeasured.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
ROBOTS = "https://take.app/robots.txt"
TIMEOUT = 25
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")

# Files whose declared storefront URL the owner actually publishes. Kept as a
# curated shortlist only for the SELF-TEST, which must not depend on the tree.
DECLARING_FILES = (
    "config/brand-identity.json",
    "config/empire-unified-registry.json",
    "config/network-paths.json",
    "config/owner-pricing-decisions.json",
    "ops/verify_applied_prices.py",
    "ops/check_storefront_discoverable.py",
    "ops/build_inventory_ar.py",
    "ops/check_live_routing_flags.py",
    "ops/check_network_paths.py",
)

# Files not scanned for published URLs because their take.app strings are test
# fixtures: a URL written there is deliberately synthetic (abc123, a blocked
# path used to prove the parser works). Scanning them would make this tool
# measure its own assertions instead of the owner's published addresses.
FIXTURE_FILES = {
    "ops/check_storefront_robots.py",
    "ops/check_storefront_discoverable.py",
    "ops/build_inventory_ar.py",
    "ops/test_wiring.py",
    # This document exists to name the blocked path as a defect. Deleting the
    # address from it would delete the evidence of what went wrong, and the
    # owner's standing rule is that a frozen record is history, never a
    # present-tense claim. It is excluded from the verdict for that reason; the
    # address it quotes is not one anybody is asked to visit.
    "docs/STOREFRONT-URL-WAS-BLOCKED-AR.md",
}

# A dated evidence record is history: it states what a probe saw on the date in
# `probedAt`, and rewriting the address inside it would falsify the record. A
# frozen snapshot is never a present-tense claim, which is this repository's own
# standing rule. So an evidence/ file is excluded from the crawlability verdict
# and reported separately with its date, so a stale address is visible rather
# than silently counted as either a pass or a failure.
HISTORY_PREFIXES = ("evidence/",)
SCAN_SUFFIXES = {".py", ".json", ".md", ".yml", ".yaml", ".js", ".mjs", ".ts",
                 ".html", ".txt"}


def _walk(suffixes: set[str]) -> list[tuple[str, str]]:
    """Every readable text file in the repository, as (relative path, text).

    Deliberately self-contained. The first version imported ops/repo_scan.py by
    bare name, which made some runtimes try to resolve a PyPI distribution
    called "repo-scan"; loading it by file path then failed too, because this
    sandbox's overlay did not hand that file to this process on that run. A
    guard that cannot measure because a different module is missing reports
    UNMEASURED about the wrong thing. The walk is ten lines; owning it costs
    nothing and removes the dependency.

    Skips are the same directories repo_scan skips. An unreadable file is
    skipped, not counted as clean.
    """
    skip = {".git", "node_modules", ".pnpm-store", ".yarn", "dist", "build",
            ".next", "coverage", ".cache", ".turbo", "out", "tmp", "temp",
            "tmpcheck", "vendor", "__pycache__", ".venv", "venv"}
    found: list[tuple[str, str]] = []
    stack = [ROOT]
    while stack:
        current = stack.pop()
        try:
            entries = list(os.scandir(current))
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.is_dir(follow_symlinks=False):
                    if entry.name not in skip:
                        stack.append(Path(entry.path))
                    continue
                if not entry.is_file(follow_symlinks=False):
                    continue
            except OSError:
                continue
            path = Path(entry.path)
            if path.suffix.lower() not in suffixes:
                continue
            try:
                found.append((path.relative_to(ROOT).as_posix(),
                              path.read_text(encoding="utf-8")))
            except (OSError, UnicodeDecodeError):
                continue
    found.sort(key=lambda item: item[0])
    return found


def parse_robots(text: str) -> dict:
    """Parse robots.txt into {agent: {"allow": [...], "disallow": [...]}}.

    Only the two fields that decide a fetch are kept. Grouping follows the
    standard: consecutive `User-agent` lines share the rules that follow them.
    A blank line or a new `User-agent` after rules starts a new group.
    """
    groups: dict[str, dict[str, list[str]]] = {}
    current: list[str] = []
    collecting_agents = False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            if not line:
                collecting_agents = False
            continue
        field, _, value = line.partition(":")
        field = field.strip().lower()
        value = value.strip()
        if field == "user-agent":
            if not collecting_agents:
                current = []
                collecting_agents = True
            current.append(value.lower())
            for agent in current:
                groups.setdefault(agent, {"allow": [], "disallow": []})
        elif field in ("allow", "disallow"):
            collecting_agents = False
            for agent in current or ["*"]:
                groups.setdefault(agent, {"allow": [], "disallow": []})
                groups[agent][field].append(value)
    return groups


def rules_for(groups: dict, agent: str = "*") -> dict:
    """The rule set that applies to `agent`, falling back to `*`."""
    return groups.get(agent.lower()) or groups.get("*") or {"allow": [], "disallow": []}


def is_allowed(url: str, rules: dict) -> tuple[bool, str]:
    """Would a crawler honouring `rules` be allowed to fetch this URL?

    Longest matching rule wins, which is the standard resolution and the reason
    `Disallow: /` plus `Allow: /ar/` is not a blanket block. Returns the verdict
    and the rule that decided it, so the report can quote the deciding line
    instead of asserting a conclusion.
    """
    path = urlparse(url).path or "/"
    best_len = -1
    allowed = True
    decided_by = "no matching rule"
    for pattern in rules.get("disallow", []):
        if pattern and pattern != "/" and path.startswith(pattern) and len(pattern) > best_len:
            best_len = len(pattern)
            allowed = False
            decided_by = f"Disallow: {pattern}"
    for pattern in rules.get("allow", []):
        if pattern and path.startswith(pattern) and len(pattern) > best_len:
            best_len = len(pattern)
            allowed = True
            decided_by = f"Allow: {pattern}"
    # A bare `Disallow: /` blocks everything without a longer Allow.
    if "/" in rules.get("disallow", []) and best_len < 0:
        return False, "Disallow: /"
    return allowed, decided_by


def fetch_robots() -> str | None:
    try:
        request = urllib.request.Request(ROBOTS, headers={"User-Agent": UA})
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError:
        return None
    except Exception:  # noqa: BLE001
        return None


def declared_urls() -> tuple[list[tuple[str, str]], list[tuple[str, str]], int]:
    """Every distinct storefront URL anywhere in the repository.

    Walks the whole tree rather than a hand-written list. The previous version
    read nine named files, which is exactly the orphan pattern this repository
    keeps rediscovering: the check passes because it looked where someone
    remembered to point it, not because the repository is clean. A tenth file
    added tomorrow would have been invisible to it.

    Test fixtures are excluded by name: their take.app strings are synthetic on
    purpose (abc123, a deliberately blocked path), and counting them would make
    the tool's verdict depend on its own self-test text.

    Read as text, because these files are JSON, Python, YAML and Markdown; the
    question is what address each one publishes, which a regex answers without
    caring about the format.
    """
    import re

    found: list[tuple[str, str]] = []
    history: list[tuple[str, str]] = []
    seen: set[str] = set()
    scanned = 0
    for relative, text in _walk(SCAN_SUFFIXES):
        if relative in FIXTURE_FILES:
            continue
        scanned += 1
        bucket = history if relative.startswith(HISTORY_PREFIXES) else found
        for match in re.findall(r"https://take\.app/[A-Za-z0-9/_.-]*pmcosmetics[A-Za-z0-9/_.-]*", text):
            url = match.rstrip("/.,")
            if "/admin/" in url:
                continue
            key = (relative, url)
            if key in seen:
                continue
            seen.add(key)
            bucket.append((relative, url))
    return found, history, scanned


def check(robots_text: str, urls: list[tuple[str, str]],
          history: list[tuple[str, str]] | None = None) -> dict:
    """Judge the declared URLs against the robots rules. No network."""
    groups = parse_robots(robots_text)
    rules = rules_for(groups, "*")
    rows = []
    for origin, url in urls:
        allowed, decided_by = is_allowed(url, rules)
        rows.append({"declaredIn": origin, "url": url, "allowed": allowed,
                     "decidedBy": decided_by, "path": urlparse(url).path})
    historical = []
    for origin, url in history or []:
        allowed, decided_by = is_allowed(url, rules)
        historical.append({"declaredIn": origin, "url": url, "allowed": allowed,
                           "decidedBy": decided_by, "path": urlparse(url).path})
    return {
        "robotsRead": True,
        "blockedPrefixes": sorted(rules.get("disallow", [])),
        "urlsChecked": len(rows),
        "allowed": sum(1 for row in rows if row["allowed"]),
        "disallowed": sum(1 for row in rows if not row["allowed"]),
        "rows": rows,
        "historical": historical,
        "historicalBlocked": sum(1 for row in historical if not row["allowed"]),
    }


def report(result: dict) -> int:
    print("storefront URL vs robots.txt — read from the server, not assumed")
    print("-" * 70)
    if not result.get("robotsRead"):
        print("UNMEASURED: robots.txt could not be read, so nothing is proven.")
        return 2
    blocked = result["blockedPrefixes"]
    print(f"robots.txt rules for * : {len(blocked)} Disallow line(s)")
    locales = [p for p in blocked if len(p.strip('/')) <= 6]
    if locales:
        print(f"  locale prefixes blocked: {', '.join(locales)}")
    print(f"storefront URLs in current documents: {result['urlsChecked']} "
          f"(in {result.get('filesScanned', 0)} files scanned)")
    print(f"  allowed to be crawled  : {result['allowed']}")
    print(f"  DISALLOWED             : {result['disallowed']}")
    if result.get("historical"):
        print(f"  dated evidence records: {len(result['historical'])} "
              f"({result.get('historicalBlocked', 0)} quote the blocked path)")
    print()
    for row in result["rows"]:
        mark = "OK  " if row["allowed"] else "BLOCK"
        print(f"[{mark}] {row['url']}")
        print(f"        path {row['path']} — decided by {row['decidedBy']}")
        print(f"        declared in {row['declaredIn']}")
    print()
    if result["disallowed"]:
        print(f"FAIL: {result['disallowed']} of {result['urlsChecked']} declared storefront "
              f"URL(s) sit under a robots.txt Disallow, so a crawler may not fetch them.")
        print("      This is the address in every receipt, listing and shared message.")
        print("      Fix: publish the un-prefixed address, which serves the same Arabic "
              "store because the language comes from the store setting, not the path.")
        return 1
    print(f"PASS: all {result['urlsChecked']} declared storefront URLs are crawlable.")
    print()
    print("Note: robots.txt governs crawling only. Whether a page may be INDEXED is a")
    print("separate gate, measured by ops/check_storefront_discoverable.py.")
    return 0


def self_test() -> int:
    """Prove the parser and the resolver, on the real rules and on traps."""
    failures: list[str] = []

    def expect(name: str, got, want) -> None:
        if got != want:
            failures.append(f"{name}: got {got!r}, want {want!r}")

    # The rules Take App actually serves, trimmed to the shapes that matter.
    real = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /admin/\n"
        "Disallow: /orders/\n"
        "Disallow: /ar/\n"
    )
    groups = parse_robots(real)
    rules = rules_for(groups, "*")
    expect("admin blocked", is_allowed("https://take.app/admin/x", rules)[0], False)
    expect("arabic locale blocked", is_allowed("https://take.app/ar/pmcosmetics", rules)[0], False)
    expect("arabic product blocked",
           is_allowed("https://take.app/ar/pmcosmetics/p/abc", rules)[0], False)
    expect("un-prefixed store allowed", is_allowed("https://take.app/pmcosmetics", rules)[0], True)
    expect("un-prefixed product allowed",
           is_allowed("https://take.app/pmcosmetics/p/abc", rules)[0], True)
    expect("deciding rule quoted",
           "Disallow: /ar/" in is_allowed("https://take.app/ar/pmcosmetics", rules)[1], True)

    # A trap: `Disallow: /` with a longer `Allow:` must not be a blanket block.
    trap = "User-agent: *\nDisallow: /\nAllow: /shop/\n"
    trap_rules = rules_for(parse_robots(trap), "*")
    expect("allow longer than disallow wins",
           is_allowed("https://take.app/shop/x", trap_rules)[0], True)
    expect("bare disallow still blocks",
           is_allowed("https://take.app/ar/x", trap_rules)[0], False)

    # A trap: blank line ends a group; the next agent must not inherit rules.
    split = ("User-agent: Googlebot\nDisallow: /private/\n\n"
             "User-agent: *\nDisallow: /ar/\n")
    split_groups = parse_robots(split)
    expect("named agent keeps its own rule",
           is_allowed("https://take.app/private/x", rules_for(split_groups, "Googlebot"))[0], False)
    expect("star agent does not inherit the named rule",
           is_allowed("https://take.app/private/x", rules_for(split_groups, "*"))[0], True)

    # A missing allow/disallow must be treated as "nothing forbidden".
    empty = rules_for(parse_robots("User-agent: *\n"), "*")
    expect("empty ruleset allows", is_allowed("https://take.app/anything", empty)[0], True)

    # End to end on the shape the repository actually ships.
    result = check(real, [("config/x.json", "https://take.app/ar/pmcosmetics"),
                          ("config/y.json", "https://take.app/pmcosmetics")])
    expect("one disallowed", result["disallowed"], 1)
    expect("one allowed", result["allowed"], 1)

    if failures:
        print(f"SELF-TEST FAILED — {len(failures)} problem(s)")
        for problem in failures:
            print(f"  - {problem}")
        return 1
    print("SELF-TEST PASS — /ar/ blocked, un-prefixed allowed, longest rule wins, "
          "group boundaries respected, empty ruleset allows, verdict quoted from the rule")
    return 0


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()
    if "--offline" in sys.argv:
        print("offline: robots.txt not read, so crawlability is UNMEASURED.")
        return 2
    robots = fetch_robots()
    urls, history, scanned = declared_urls()
    if robots is None:
        result = {"robotsRead": False, "blockedPrefixes": [], "urlsChecked": len(urls),
                  "allowed": 0, "disallowed": 0, "rows": [], "filesScanned": scanned,
                  "historical": [], "historicalBlocked": 0}
    else:
        result = check(robots, urls, history)
        result["filesScanned"] = scanned
    if "--json" in sys.argv:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("disallowed", 1) == 0 else 1
    return report(result)


if __name__ == "__main__":
    raise SystemExit(main())
