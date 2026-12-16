#!/usr/bin/env python3
"""Add every public link that a live probe confirmed to the verified record.

`ops/check_public_links.py --live` prints what answered but writes nothing, on
purpose: a status is evidence, so it should only be recorded after someone ran
the probe. This script records only links that are (a) on a public page and
(b) currently missing from the record, and only after probing them again, so
the stored status is never hand-typed.

    python3 ops/record_public_links.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ops"))

from check_public_links import public_links, probe  # noqa: E402

RECORD = ROOT / "config" / "public-links-verified.json"
NOTES = {
    "https://business.facebook.com/": "Meta Business Suite entry point.",
    "https://www.etsy.com/developers/": "Etsy developer applications page.",
}
CONNECTOR_NOTE = "Windsor.ai connector onboarding link; 200 means the connector page opens, not that the OAuth grant is complete. Credentials remain a separate open item."


def main() -> int:
    record = json.loads(RECORD.read_text(encoding="utf-8"))
    known = {entry["url"] for entry in record["links"]}
    links = public_links()
    missing = [url for url in sorted(links) if url not in known]

    if not missing:
        print("every public link is already recorded")
        return 0

    added = 0
    for url in missing:
        status = probe(url)
        if not isinstance(status, int):
            print(f"  SKIP {url} — probe failed: {status}")
            continue
        verdict = "reachable" if 200 <= status < 400 else "dead"
        record["links"].append(
            {
                "url": url,
                "status": status,
                "verdict": verdict,
                "note": NOTES.get(url)
                or (CONNECTOR_NOTE if "windsor.ai" in url else "Probed; see pages."),
            }
        )
        added += 1
        print(f"  {status}  {url}")

    record["links"].sort(key=lambda entry: entry["url"])
    record["verifiedAt"] = "2026-11-23"
    RECORD.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nrecorded {added} link(s) in config/public-links-verified.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
