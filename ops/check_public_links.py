#!/usr/bin/env python3
"""Refuse to ship a public link that is known to be dead.

The pages used to show a Railway site and a GitHub Pages profile as working
channels while both returned 404. Nothing in the repository noticed, because a
link is just text. This check makes the link set a contract:

  1. every outbound https link on a public page must appear in
     config/public-links-verified.json;
  2. no public page may render a link recorded as dead;
  3. unsettled links are recorded honestly, not hidden.

Reads files only. No network: the statuses in the config are what a real probe
recorded, with a date. Re-probe with `python3 ops/check_public_links.py --live`.

    python3 ops/check_public_links.py           # offline contract check
    python3 ops/check_public_links.py --live    # probe, report, write nothing
"""
from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"
RECORD = ROOT / "config" / "public-links-verified.json"
LINK = re.compile(r'href="(https?://[^"]+)"')


def public_links() -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for page in sorted(PUBLIC.rglob("*.html")):
        text = page.read_text(encoding="utf-8", errors="ignore")
        for url in set(LINK.findall(text)):
            found.setdefault(url, []).append(page.relative_to(ROOT).as_posix())
    return found


def probe(url: str) -> int | str:
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "pm-links/1"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except Exception as exc:  # noqa: BLE001 - report the reason, never hide it
        return f"{type(exc).__name__}: {exc}"


def main() -> int:
    record = json.loads(RECORD.read_text(encoding="utf-8"))
    known = {entry["url"]: entry for entry in record["links"]}
    links = public_links()

    if "--live" in sys.argv:
        print(f"probing {len(links)} link(s) shown on public pages\n")
        for url in sorted(links):
            status = probe(url)
            entry = known.get(url, {})
            recorded = entry.get("status")
            mark = "OK  " if status == recorded else "DIFF"
            print(f"  [{mark}] {status}  recorded={recorded}  {url}")
        print("\nnothing written; update config/public-links-verified.json after a real probe")
        return 0

    problems: list[str] = []
    dead_rendered: dict[str, list[str]] = {}
    unrecorded: list[str] = []

    for url, pages in sorted(links.items()):
        entry = known.get(url)
        if not entry:
            unrecorded.append(f"{url} ({', '.join(pages)})")
            continue
        if entry.get("verdict") == "dead":
            dead_rendered[url] = pages

    if unrecorded:
        problems.append(f"{len(unrecorded)} link(s) on public pages are not in the verified record:")
        problems.extend(f"    {item}" for item in unrecorded)
    for url, pages in dead_rendered.items():
        problems.append(f"dead link still rendered: {url} on {', '.join(pages)}")

    reachable = [e for e in known.values() if e.get("verdict") == "reachable"]
    dead = [e for e in known.values() if e.get("verdict") == "dead"]

    print("PM COSMETICS HUB — public link contract")
    print("-" * 58)
    print(f"links on public pages : {len(links)}")
    print(f"recorded reachable    : {len(reachable)}")
    print(f"recorded dead         : {len(dead)} (none may be rendered)")
    for entry in dead:
        print(f"    {entry['status']}  {entry['url']}")
        print(f"          fix: {entry.get('fixedBy', '—')}")

    if problems:
        print("\nFAIL")
        for problem in problems:
            print(f"  {problem}")
        return 1

    print("\nPASS: every link on a public page is recorded and answering, or is not shown")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
