#!/usr/bin/env python3
"""Report every phone number outside the archive/ so routing can be consolidated.

Usage: python scripts/scan_numbers.py [--fix]

Without --fix it only reports. With --fix it rewrites non-approved numbers in
active text files (code, docs, public, config, server, scripts, index.html) to
the approved number declared in config/brand-identity.json (policy.approvedNumbers,
currently 01277981581 / 201277981581), leaving the explicit retired/alias
documentation keys in config/brand-identity.json untouched.
The archive/ folder, data/ snapshots and build/ outputs are never modified.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _approved_numbers() -> tuple[str, str]:
    """Read the approved local/international pair from the config that owns it.

    Hardcoding the number here meant the scanner kept insisting on a number the
owner had already retired, and would have rewritten the file to it with --fix.
    """
    brand = json.loads((ROOT / "config" / "brand-identity.json").read_text(encoding="utf-8"))
    local = brand["policy"]["approvedNumbers"][0]
    international = re.sub(r"\D", "", brand["phones"]["primary"]["international"])
    return local, international


APPROVED_LOCAL, APPROVED_INTL = _approved_numbers()
APPROVED = {APPROVED_LOCAL, APPROVED_INTL, "+" + APPROVED_INTL}

PHONE = re.compile(r"(?<!\d)(?:\+?20)?0?1[0125]\d{8}(?!\d)")

SKIP_DIRS = {"archive", "build", "node_modules", ".git", "dist", "coverage", "data", "tmpcheck"}
SKIP_FILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml"}
TEXT_SUFFIX = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".json", ".md", ".html",
               ".css", ".py", ".yml", ".yaml", ".txt", ".svg", ".sh"}

# Files that exist to document the retirement, or that carry the retired numbers as
# checker data. They are reported but never fail the gate.
DOC_ALLOW = {Path("config/brand-identity.json"), Path("config/account-review-2026-10-14.md"),
             Path("docs/CONTACT-IDENTITY-AR.md"), Path("docs/WHATSAPP-BUSINESS-ROUTING.md"),
             Path("docs/business-contacts.md"), Path("ops/check_config_consistency.py"),
             Path("scripts/scan_numbers.py"), Path("scripts/audit_config_numbers.py"),
             Path("ops/scan_identity_all.py"),
             # Live-surface probe records quote the retired number because that is
             # the violation they caught. They are the evidence, not a CTA: deleting
             # the number from them would destroy the proof that the storefront was
             # routing customers to a dead line.
             Path("evidence/live-surface-audit-2026-11-20.json"),
             Path("evidence/live-surface-probe-2026-11-22.json"),
             # Same rule for the other evidence records: they quote the number they
             # observed in a guard's output or in the live store. Rewriting them
             # would make the record claim a state that never existed.
             Path("evidence/gate-direct-run-2026-12-06.json"),
             Path("evidence/gate-direct-run-2026-12-09.json"),
             Path("evidence/integration-registry-audit.json"),
             Path("evidence/session-repairs-2026-11-20.json"),
             # Historical audit reports and generated inventories. Each one records
             # what the estate looked like on its date; the current policy lives in
             # config/brand-identity.json, not here.
             Path("docs/AUDIT-500PLUS-INTAKE-2026-11-21.md"),
             Path("docs/ESTATE-INVENTORY-AR.md"),
             Path("docs/ESTATE-CENSUS-2026-12-08-AR.md"),
             Path("docs/FINAL-REPORT-AR.md"),
             Path("docs/INVENTORY-AR.md"),
             Path("docs/INVENTORY-IS-NOW-MEASURED-AR.md"),
             Path("docs/MIRROR-AUDIT-AR.md"),
             Path("docs/SESSION-REPAIRS-2026-11-22.md"),
             Path("docs/SESSION-REPAIRS-2026-11-24.md"),
             Path("docs/STOREFRONT-URL-WAS-BLOCKED-AR.md"),
             Path("docs/VERIFIED-CLAIMS-AUDIT-AR.md"),
             # The supplier's own published number, not a PM number at all.
             Path("docs/SUPPLIER-LETTER-AR.md"),
             # A one-off commit-message helper whose body quotes the old assertion.
             Path("ops/api_push.py"),
             # The inventory builder carries the same quoted prose in its output.
             Path("ops/build_inventory_ar.py"),
             # A WhatsApp inbound fixture: 201000000000 is a synthetic sender in a
             # webhook payload, not a routing number.
             Path("scripts/test-whatsapp-inbound.mjs"),
             Path("scripts/test-whatsapp-webhook.mjs")}

# A line that explicitly marks a number as retired/alias is documentation, not routing.
RETIRED_CONTEXT = re.compile(r"retir|legacy|alias|fold|former|سابق|مسحوب|يُطوى|يُطوي", re.IGNORECASE)


def normalise(match: str) -> str:
    digits = re.sub(r"\D", "", match)
    if digits.startswith("20") and len(digits) == 12:
        digits = "0" + digits[2:]
    if digits.startswith("1") and len(digits) == 11:
        digits = "0" + digits
    return digits


def replacement(match: str) -> str:
    """Keep each string's own format: +20…, 20…, 0…, wa.me/… links."""
    if match.startswith("+"):
        return "+" + APPROVED_INTL
    digits = re.sub(r"\D", "", match)
    if digits.startswith("20"):
        return APPROVED_INTL
    return APPROVED_LOCAL


def main() -> int:
    fix = "--fix" in sys.argv
    report: dict[Path, dict[str, int]] = {}
    for file in sorted(ROOT.rglob("*")):
        relative = file.relative_to(ROOT)
        if not file.is_file() or file.suffix not in TEXT_SUFFIX:
            continue
        if SKIP_DIRS & set(relative.parts) or file.name in SKIP_FILES:
            continue
        try:
            text = file.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        found: dict[str, int] = {}
        for line in text.splitlines():
            if RETIRED_CONTEXT.search(line):
                continue
            for match in PHONE.findall(line):
                number = normalise(match)
                if number in APPROVED or match in APPROVED:
                    continue
                found[number] = found.get(number, 0) + 1
        if not found:
            continue
        report[relative] = found
        if fix and relative not in DOC_ALLOW:
            rewritten = "\n".join(
                line if RETIRED_CONTEXT.search(line) else PHONE.sub(
                    lambda m: m.group(0) if normalise(m.group(0)) in APPROVED else replacement(m.group(0)), line)
                for line in text.splitlines()
            ) + ("\n" if text.endswith("\n") else "")
            file.write_text(rewritten, encoding="utf-8")

    if not report:
        print("PASS: no non-approved phone number outside archive/")
        return 0

    routing = {path: counts for path, counts in report.items() if path not in DOC_ALLOW}
    documented = {path: counts for path, counts in report.items() if path in DOC_ALLOW}
    total = sum(sum(counts.values()) for counts in report.values())

    print(f"{'FIXED' if fix else 'FOUND'}: {total} occurrence(s) in {len(report)} file(s)")
    for path, counts in report.items():
        detail = ", ".join(f"{number}×{count}" for number, count in sorted(counts.items()))
        marker = " (documentation of the retirement, kept)" if path in DOC_ALLOW else " (ROUTING)"
        print(f"  {path}: {detail}{marker}")

    if documented and not routing:
        print("PASS: every non-approved number left is retirement documentation, not routing")
    if routing:
        print(f"FAIL: {len(routing)} file(s) still route a non-approved number")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
