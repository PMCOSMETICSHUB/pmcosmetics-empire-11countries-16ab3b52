"""Find every non-canonical phone number hardcoded in source and config.

The single-number policy allows only the numbers in
config/brand-identity.json -> policy.approvedNumbers. Anything else in a
public-facing surface is a real defect, so this lists the file and line rather
than a summary count.

The approved set is read from that file at run time rather than restated here: a
scanner that hardcodes the number it is scanning for reports PASS about a policy
it has quietly stopped enforcing.

    python3 ops/scan_stray_numbers.py

A number inside a PATH is a filename, not a phone. `archive/legacy-Pm/feeds/itunes/1528993866.csv`
is an inherited iTunes feed id, and reading it as a number failed this guard on
a line of evidence that was recording that very defect. The context decides,
not the digits: a match whose character before it is a path separator and whose
character after it begins a file extension is a path component, and is skipped.
The exemption lives here, visible, rather than the identifier being edited out
of the file that quotes it.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
# The shared walk is normally ops/repo_scan.py. It is preferred, but it is not
# allowed to be a single point of failure: a runtime that does not hand that one
# file to the process would otherwise stop this guard from scanning anything, and
# a number scanner that scans nothing reports PASS about a tree it never read.
# So: try the shared walk by path, and fall back to the same rules inline.
import importlib.util as _ilu  # noqa: E402

SKIP_DIRS = {".git", "node_modules", ".next", "dist", "build", "__pycache__",
             ".venv", "venv", "ios", ".devcontainer", "tmpcheck"}

try:
    _spec = _ilu.spec_from_file_location("repo_scan", Path(__file__).with_name("repo_scan.py"))
    if _spec is None or _spec.loader is None:
        raise ImportError("no loader")
    _repo_scan = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_repo_scan)
    files, read_cached = _repo_scan.files, _repo_scan.read_cached
    _WALK = "ops/repo_scan.py"
except Exception:  # noqa: BLE001 - a missing neighbour must not disable the scan
    def files():  # type: ignore[misc]
        for path in ROOT.rglob("*"):
            if path.is_file() and not any(p in SKIP_DIRS for p in path.relative_to(ROOT).parts):
                yield path

    def read_cached(path):  # type: ignore[misc]
        return path.read_text(encoding="utf-8", errors="ignore")

    _WALK = "self-contained walk (ops/repo_scan.py was not readable here)"

ROOT = Path(__file__).resolve().parent.parent


def _canonical() -> set[str]:
    """The master number in local and international form, read from config.

    This was a literal pair. It was only ever used as a narrower WhatsApp routing
    set beside the approved list, so a master change left it pointing at the old
    number — a scanner comparing against a number that no longer exists.
    """
    import json

    brand = json.loads((ROOT / "config/brand-identity.json").read_text(encoding="utf-8"))
    master = brand["masterController"]
    return {master["number"], master["international"]}


CANONICAL = _canonical()


# A number can be an approved contact without being a canonical route. The set an
# ordinary mention may carry is therefore read from config/brand-identity.json,
# the one file that owns it; CANONICAL stays the narrower WhatsApp routing set.
def _approved_local() -> set[str]:
    import json

    brand = json.loads((ROOT / "config/brand-identity.json").read_text(encoding="utf-8"))
    return {re.sub(r"\D", "", n) for n in brand["policy"]["approvedNumbers"]}


# archive/ is deliberately not scanned: it holds historical snapshots whose whole
# purpose is to preserve old text verbatim. Every other skip rule comes from
# repo_scan so this guard and its neighbours agree on what the tree is.
EXTRA_SKIP = {"archive"}
TEXT_SUFFIX = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".json", ".md", ".html", ".css", ".py", ".yml", ".yaml", ".env", ".example"}

# Egyptian mobiles: 010/011/012/015 + 8 digits, optionally prefixed by 20 or +20.
EG_MOBILE = re.compile(r"(?<![\d])(?:\+?20)?(0?1[0125]\d{8})(?![\d])")

# Files that legitimately mention retired numbers, and why. Visible on purpose:
# an exemption you cannot see is an exemption nobody audits.
EXEMPT = {
    "brand-identity.json": "numberAliases + policy.retiredNumbers: this file exists to record the retirement",
    "business-contacts.md": "has a 'Retired numbers' section by design",
    "check_config_consistency.py": "asserts the retirement map is correct",
    "audit_config_numbers.py": "scans for retired numbers",
    "scan_numbers.py": "scans for retired numbers",
    "check_approved_numbers.py": "enforces the single-number policy",
    "check_master_controller.py": "enforces the master controller number",
    "scan_stray_numbers.py": "is this scanner",
    "INVENTORY-AR.md": "generated; lists retired numbers in its change log",
    "CONTACT-IDENTITY-AR.md": "documents the single-number policy",
    "WHATSAPP-BUSINESS-ROUTING.md": "documents routing incl. retirements",
    "account-review-2026-10-14.md": "account review record",
    "live-surface-audit-2026-11-20.json": "records observed violations as evidence",
    "live-surface-probe-2026-11-22.json": "records observed violations as evidence; the retired number is quoted only as the defect found",
    "build_inventory_ar.py": "generates INVENTORY-AR.md and quotes the retired number only to name the live violation",
    "EXECUTION-AUDIT-2026-10-16.md": "historical audit; states the number is retired",
    "SESSION-REPAIRS-2026-11-24.md": "records the live wa.me defect; the retired number is quoted as the defect found, not as a route",
    "ESTATE-INVENTORY-AR.md": "census of every property; quotes the retired numbers only to name the files that used to route to them",
    "check_wa_links.py": "is the wa.me link guard; its docstring quotes the defect it exists for",
    "test_wa_guard.py": "negative tests: each retired-number string is a case that must fail, never a route",
    "pii-declared-third-party.json": "declares numbers that are somebody else's, each "
        "with the basis it rests on, so ops/check_merchant_pii.py can name them THIRD-PARTY "
        "instead of silently clearing them. They are not PM routes; the guard that reads "
        "the file refuses any entry with no basis and reports every use on every run.",
    "SUPPLIER-LETTER-AR.md": "the supplier's own published contact number, quoted from their public contact page so the letter can actually be sent. It belongs to Dermaelle, not to PM Cosmetics Hub, and is never a PM route. Exempt as a third party's number, not as a PM number.",
}


def normalise(match: str) -> str:
    digits = re.sub(r"\D", "", match)
    if digits.startswith("20"):
        digits = digits[2:]
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return "0" + digits if len(digits) == 10 else digits


def _in_path(line: str, hit: re.Match) -> bool:
    """True when the match sits inside a path: a/1234567.csv, not a phone.

    A filename is not a route. The test is positional and narrow — a separator
    immediately before, and a dot-and-suffix immediately after — so an ordinary
    number in prose, or one quoted on its own, is still judged as a number.
    """
    before = line[hit.start() - 1] if hit.start() > 0 else ""
    after = line[hit.end():hit.end() + 5]
    return before in "/\\" and bool(re.match(r"\.[A-Za-z0-9]{1,4}\b", after))


def main() -> int:
    findings: list[tuple[str, int, str]] = []
    scanned = 0

    for path in files():
        relative = path.relative_to(ROOT)
        if any(part in EXTRA_SKIP for part in relative.parts):
            continue
        if path.suffix.lower() not in TEXT_SUFFIX and path.name not in {".env", ".env.example"}:
            continue
        if path.name in EXEMPT:
            continue
        try:
            text = read_cached(path)
        except OSError:
            continue
        scanned += 1
        for number, line in enumerate(text.splitlines(), 1):
            for hit in EG_MOBILE.finditer(line):
                if normalise(hit.group(0)) not in _approved_local() and not _in_path(line, hit):
                    findings.append((str(relative), number, hit.group(0)))

    print("PM COSMETICS HUB — stray number scan")
    print("-" * 58)
    print(f"walk: {_WALK}")
    print(f"files scanned: {scanned}")
    print(f"files exempt as retirement records: {len(EXEMPT)}")
    if scanned == 0:
        print("FAIL: no file was read at all — an empty scan is not a clean tree")
        return 2
    if not findings:
        print("PASS: no non-canonical phone number in any source or config file")
        return 0

    print(f"FAIL: {len(findings)} non-canonical number(s)\n")
    for path, line, number in findings:
        print(f"  {path}:{line}  ->  {number}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
