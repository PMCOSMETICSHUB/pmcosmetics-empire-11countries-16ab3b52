#!/usr/bin/env python3
"""Verify every storefront address this estate publishes is crawlable.

The rule the estate holds itself to: an address published to a customer, printed
on packaging, or handed to a marketplace must be reachable by a crawler, because
an address a crawler may not fetch is an address nobody finds. That rule has
already been broken once — `take.app/ar/...` was published and shared while
take.app's own robots.txt serves `Disallow: /ar/`, and it took a manual read of
robots.txt on 2026-12-08 to notice. This turns that manual read into a check.

What it does, with no network:

  1. Collects every storefront address the configs publish as a customer
     address — `commerce.primaryStore.url`, `liveListing.storefrontUrl` and
     `liveListing.productUrl`. Admin addresses are listed and deliberately
     excluded: an admin console *should* be disallowed, so checking it would
     manufacture a failure.
  2. Resolves each address's host against `ops/robots-snapshots.json`, which
     holds each host's robots.txt body as actually fetched, with the date.
  3. Applies the robots rule the way a crawler does: the longest matching
     rule wins, `Allow` wins a tie, and the `User-agent: *` group is the group
     that applies.
  4. Fails if a published address is disallowed, if its host has no snapshot
     (an unchecked address is not a checked one), or if our own
     `public/robots.txt` disallows the storefront from the site it serves.
  5. NOTES a snapshot older than its `maxAgeDays`, without failing: a stale
     snapshot still describes a real block, and failing here would only teach
     people to bump a date.

`--self-test` mutates a copy and asserts each rule actually bites.

    python3 ops/check_storefront_robots.py
    python3 ops/check_storefront_robots.py --self-test
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOTS = ROOT / "ops" / "robots-snapshots.json"
BRAND = ROOT / "config" / "brand-identity.json"
PRICING = ROOT / "config" / "owner-pricing-decisions.json"
OWN_ROBOTS = ROOT / "public" / "robots.txt"

# Where a published customer address lives. Each entry is (file, path, why).
ADDRESS_SOURCES = [
    (BRAND, "commerce.primaryStore.url",
     "the canonical Shopify storefront the brand record publishes"),
    (PRICING, "decisions.0.liveListing.storefrontUrl",
     "the live ordering store the owner publishes and shares"),
    (PRICING, "decisions.0.liveListing.productUrl",
     "the product page a customer is sent to from the storefront"),
]

# Addresses that are deliberately not customer addresses. Recorded rather than
# silently skipped, so nobody has to wonder whether they were forgotten.
EXCLUDED = [
    ("decisions.0.liveListing.storeAdminUrl",
     "an admin console, not a customer address — a crawlable admin would be the defect"),
]


def load_json(path: Path):
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def dig(document, dotted: str):
    node = document
    for part in dotted.split("."):
        if node is None:
            return None
        if part.isdigit():
            index = int(part)
            if not isinstance(node, list) or index >= len(node):
                return None
            node = node[index]
        else:
            if not isinstance(node, dict):
                return None
            node = node.get(part)
    return node


def parse_robots(body: str, agent: str = "*") -> list[tuple[str, str]]:
    """The (verb, path) rules in the group that applies to `agent`."""
    groups: dict[str, list[tuple[str, str]]] = {}
    current: list[str] = []
    expecting_agent = True
    for raw in body.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip().lower()
        value = value.strip()
        if key == "user-agent":
            if not expecting_agent:
                current = []
                expecting_agent = True
            current.append(value.lower())
            groups.setdefault(value.lower(), [])
        elif key in ("allow", "disallow"):
            expecting_agent = False
            for name in current:
                groups.setdefault(name, []).append((key, value))
    return groups.get(agent.lower(), [])


def robots_allows(body: str, url: str, agent: str = "*") -> tuple[bool, str]:
    """Apply the longest-match rule, Allow winning a tie, as a crawler does."""
    rules = parse_robots(body, agent)
    path = urlsplit(url).path or "/"
    if urlsplit(url).query:
        path += "?" + urlsplit(url).query
    best: tuple[int, str] | None = None
    for verb, rule in rules:
        if not rule:
            # `Disallow:` with no value forbids nothing.
            continue
        pattern = re.escape(rule).replace(r"\*", ".*")
        if rule.endswith("$"):
            pattern = re.escape(rule[:-1]).replace(r"\*", ".*") + "$"
        if re.match(pattern, path):
            score = (len(rule), verb)
            if best is None or score > best:
                best = score
    if best is None:
        return True, "no rule matches " + path
    verb = best[1]
    return verb == "allow", f"longest matching rule is `{verb}` on {path}"


def snapshots() -> dict:
    document = load_json(SNAPSHOTS)
    if document is None:
        raise SystemExit("FAIL: ops/robots-snapshots.json is missing — without it no "
                         "published address can be checked, and a storefront that is "
                         "not checked is not a storefront that is reachable")
    out = {}
    for snap in document.get("snapshots", []):
        host = (snap.get("host") or "").lower()
        if not host:
            raise SystemExit("FAIL: a robots snapshot has no host")
        if "body" not in snap:
            raise SystemExit(f"FAIL: the robots snapshot for {host} has no body — "
                             "a snapshot without rules verifies nothing")
        out[host] = snap
    return out


def published() -> list[tuple[str, str, str]]:
    out = []
    for path, dotted, why in ADDRESS_SOURCES:
        document = load_json(path)
        if document is None:
            raise SystemExit(f"FAIL: {path.relative_to(ROOT)} is missing — a published "
                             "address cannot be checked if its record is gone")
        value = dig(document, dotted)
        if not value:
            raise SystemExit(f"FAIL: {path.relative_to(ROOT)} no longer carries {dotted} — "
                             "either restore it or take it out of ADDRESS_SOURCES; an "
                             "address this guard cannot find is one it silently stopped checking")
        out.append((dotted, value, why))
    return out


def check_addresses(snaps: dict, addresses: list, problems: list, notes: list) -> None:
    today = dt.date.today()
    for dotted, url, why in addresses:
        host = (urlsplit(url).hostname or "").lower()
        snap = snaps.get(host)
        if snap is None:
            problems.append(f"{dotted} publishes {url} on {host}, and no robots snapshot "
                            f"covers {host} — that address has never been checked")
            continue
        allowed, reason = robots_allows(snap["body"], url)
        if not allowed:
            problems.append(f"{dotted} publishes {url}, which {host}'s robots.txt "
                            f"disallows ({reason}) — a customer address under a crawler "
                            "block is an address nobody finds")
        stamp = snap.get("fetchedAt")
        if stamp:
            age = (today - dt.date.fromisoformat(stamp)).days
            limit = int(snap.get("maxAgeDays", 90))
            if age > limit:
                notes.append(f"{host} robots snapshot is {age} days old (limit {limit}) — "
                             "re-fetch it so the check describes today")


def check_own_robots(problems: list) -> None:
    if not OWN_ROBOTS.is_file():
        problems.append("public/robots.txt is missing — the site this repository serves "
                        "would publish no crawl rule at all")
        return
    body = OWN_ROBOTS.read_text(encoding="utf-8")
    rules = parse_robots(body, "*")
    if not rules:
        return
    for verb, rule in rules:
        if verb == "disallow" and rule in ("/", "/*"):
            problems.append(f"public/robots.txt disallows `{rule}` for every agent — the "
                            "site's own pages, including any storefront link, would be "
                            "uncrawlable")
    if "sitemap" not in body.lower():
        problems.append("public/robots.txt names no sitemap — a crawler has no map of "
                        "the catalogue")


def run(snaps: dict, addresses: list, own_body: str, problems: list, notes: list) -> None:
    check_addresses(snaps, addresses, problems, notes)
    # The caller passes the own-robots body so --self-test can mutate it.
    if own_body is None:
        check_own_robots(problems)
        return
    rules = parse_robots(own_body, "*")
    for verb, rule in rules:
        if verb == "disallow" and rule in ("/", "/*"):
            problems.append(f"public/robots.txt disallows `{rule}` for every agent — the "
                            "site's own pages, including any storefront link, would be "
                            "uncrawlable")
    if "sitemap" not in own_body.lower():
        problems.append("public/robots.txt names no sitemap — a crawler has no map of "
                        "the catalogue")


def load_all():
    snaps = snapshots()
    addresses = published()
    own = OWN_ROBOTS.read_text(encoding="utf-8") if OWN_ROBOTS.is_file() else None
    return snaps, addresses, own


def self_test() -> int:
    snaps, addresses, own = load_all()
    problems: list[str] = []
    notes: list[str] = []
    run(snaps, addresses, own, problems, notes)
    if problems:
        print("FAIL: the real tree already has a storefront problem — "
              "self-test needs a passing baseline:")
        for p in problems:
            print("  -", p)
        return 1

    takeover = "User-agent: *\nDisallow: /\n"

    def swap_host_rule(s, a):
        copy = {k: dict(v) for k, v in s.items()}
        for host in copy:
            if "take.app" in host:
                copy[host]["body"] = takeover
        return copy, a, own

    def drop_snapshot(s, a):
        return {}, a, own

    def ar_prefix(s, a):
        return s, [(d, u.replace("take.app/pmcosmetics", "take.app/ar/pmcosmetics"), w)
                   for d, u, w in a], own

    def block_own_site(s, a):
        return s, a, "User-agent: *\nDisallow: /\n"

    def no_sitemap(s, a):
        return s, a, "User-agent: *\nDisallow: /api/\n"

    cases = [
        ("a host disallowing every path is caught", swap_host_rule),
        ("an address on an unchecked host is caught", drop_snapshot),
        ("the retired /ar/ address is caught", ar_prefix),
        ("our own site blocking every path is caught", block_own_site),
        ("our own robots.txt without a sitemap is caught", no_sitemap),
    ]
    failures = 0
    for name, mutate in cases:
        s, a, o = mutate(snaps, addresses)
        probs: list[str] = []
        nts: list[str] = []
        run(s, a, o, probs, nts)
        if probs:
            print(f"  PASS  self-test: {name} -> {probs[0][:100]}")
        else:
            print(f"  FAIL  self-test: {name} -> the check did not notice")
            failures += 1
    return 1 if failures else 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        code = self_test()
        if code:
            return code

    snaps, addresses, own = load_all()
    rows = []
    problems: list[str] = []
    notes: list[str] = []
    for dotted, url, why in addresses:
        host = (urlsplit(url).hostname or "").lower()
        snap = snaps.get(host)
        if snap:
            allowed, reason = robots_allows(snap["body"], url)
            rows.append((url, host, "ALLOWED" if allowed else "DISALLOWED", snap.get("fetchedAt")))
        else:
            rows.append((url, host, "UNCHECKED", None))
    run(snaps, addresses, own, problems, notes)

    print("Published storefront addresses vs the hosts' robots.txt")
    for url, host, verdict, stamp in rows:
        print(f"  {verdict:10} {url}")
        print(f"             {host}, snapshot {stamp or 'none'}")
    print()
    print(f"  checked: {len(addresses)} published address(es) across "
          f"{len({r[1] for r in rows})} host(s)")
    for dotted, why in EXCLUDED:
        print(f"  excluded: {dotted} — {why}")
    for n in notes:
        print("  NOTE", n)
    if problems:
        print(f"\nFAIL: {len(problems)} problem(s)")
        for p in problems:
            print("  -", p)
        return 1
    print("  PASS  every published storefront address is crawlable")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
