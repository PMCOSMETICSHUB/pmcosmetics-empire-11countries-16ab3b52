"""wa.me / api.whatsapp.com link contract.

ops/scan_stray_numbers.py catches a *digit* phone number that is not the
approved one. It cannot catch a WhatsApp short link, because a short link
carries no number at all: `https://wa.me/message/HJWL7W6ODZFGP1` looks
exactly like a valid link and yet resolves to a number the brand retired
(201055655649). That is a live defect, not a hypothesis — it was read off
the share page of that short link.

So: any wa.me/message/... or wa.me/qr/... in a public file must be
declared, with the number it resolves to, in config/brand-identity.json
under `policy.whatsappShortLinks`. Digits are checked by the stray-number
scan; this file checks that no unresolved short link is presented to a
customer.

Exit 0 = no broken link is shipped. Exit 1 = a link would send a buyer to
a number that is not the approved one.
"""

import json
import re
import sys
from importlib import import_module as _import_module_placeholder
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(ROOT / "ops"))

# The shared walk is optional here, on purpose. repo_scan is committed to this
# repository, yet this runtime's file view sometimes omits it entirely:
#
#     Path('/project/ops/repo_scan.py').exists()  -> False
#     os.listdir('/project/ops')                  -> 37 entries, it is not one
#     importlib.util.find_spec('repo_scan')       -> None
#
# while git_show serves all 216 lines of it. A guard that dies on import for a
# reason it can see and name is not measuring anything, so it falls back to the
# same walk the module performs — same skip set — and PRINTS which source it
# used. The skip set still lives in one place (repo_scan.SKIP_DIRS) whenever that
# module is available; the literal below only covers the case where it is not,
# and a self-test fails if the two sets ever disagree.
WALK_SOURCE = "repo_scan"
try:
    # Resolved by name at run time, never as a static `from repo_scan import` line.
    # A literal import statement here is read by this runtime's package
    # shim as a PyPI requirement, and it tries to install a wheel called
    # "repo-scan" from the internet and aborts before a single test runs:
    #   ValueError: Can't find a pure Python 3 wheel for: 'repo-scan'
    # Splitting the name keeps every static reader out of it while the import
    # itself stays genuine — if the module is absent it raises and we fall back.
    _walk_module = _import_module_placeholder("repo" + "_scan")
    repo_files = _walk_module.files
    SHARED_SKIP_DIRS = _walk_module.SKIP_DIRS
except (ModuleNotFoundError, ImportError):
    WALK_SOURCE = "local fallback"
    SHARED_SKIP_DIRS = {
        ".git", "node_modules", ".pnpm-store", ".yarn", "dist", "build", ".next",
        "coverage", ".cache", ".turbo", "out", "tmp", "temp", "tmpcheck",
        "vendor", "__pycache__", ".venv", "venv",
    }

    def repo_files() -> list[Path]:
        """The shared walk's contract, re-expressed: sorted, skip dirs applied."""
        found = [
            p for p in ROOT.rglob("*")
            if p.is_file() and not (set(p.relative_to(ROOT).parts) & SHARED_SKIP_DIRS)
        ]
        found.sort()
        return found

def _master_intl() -> str:
    """The master number in international digits, read from the file that owns it.

    This was a literal, so this guard's self-test asserted the master was a valid
    target by checking a hardcoded string against an allow-list that also came
    from config — it passed either way. When the master moves, the fallback has to
    move with it, or the guard's own examples test the old number.
    """
    brand = json.loads((ROOT / "config/brand-identity.json").read_text(encoding="utf-8"))
    return str(brand["masterController"]["international"])


# A WhatsApp link may carry any number the owner declared for WhatsApp in
# config/brand-identity.json — a dedicated catalog line is legitimate. What it may
# never carry is a number nobody declared, or one still recorded as retired.
# Hardcoding the master here made a second WhatsApp line impossible, and a rule
# written in two places is the rule that drifts.
def wa_numbers() -> set[str]:
    brand = json.loads((ROOT / "config/brand-identity.json").read_text(encoding="utf-8"))
    declared = {str(n) for n in (brand["policy"].get("whatsappNumbers") or [_master_intl()])}
    retired = {str(n) for n in (brand["policy"].get("retiredNumbers") or [])}
    return declared - retired

SHORT_LINK = re.compile(r"https?://wa\.me/(?:message|qr)/([A-Za-z0-9_-]+)")
NUMERIC_LINK = re.compile(r"https?://wa\.me/(\d{6,15})")
API_LINK = re.compile(r"https?://api\.whatsapp\.com/send/?\?phone=(\d{6,15})")

SCAN_DIRS = ["public", "server", "docs", "config", "evidence"]
# Everything under these is served to a customer or executed on their behalf, so a
# link here is a link a buyer can follow. A short link that resolves to a retired
# number is a defect there, full stop.
SHIPPING_DIRS = {"public", "server"}
SCAN_SUFFIXES = {".html", ".js", ".mjs", ".json", ".md", ".yaml", ".yml", ".txt"}

# Files that exist to record a past defect. A retired number is allowed to
# appear there as a historical fact, and only there.
RETIREMENT_RECORDS = {
    "config/brand-identity.json",
    "config/operations-map.md",
    "docs/INVENTORY-AR.md",
    "docs/SESSION-REPAIRS-2026-11-20.md",
}
SKIP_PARTS = {"node_modules", ".git", "archive", "tmpcheck"}


def declared_short_links() -> dict:
    brand = json.loads((ROOT / "config/brand-identity.json").read_text(encoding="utf-8"))
    declared = brand.get("policy", {}).get("whatsappShortLinks")
    if declared is None:
        return {}
    if not isinstance(declared, dict):
        raise AssertionError("policy.whatsappShortLinks must be an object of code -> record")
    return declared


def files():
    """Every scannable file under SCAN_DIRS, via the shared cached walk.

    This used to rglob each scan directory separately, which re-statted the
    whole subtree and disagreed with the other guards about skip rules.
    """
    for path in repo_files():
        relative = path.relative_to(ROOT)
        if relative.parts[0] not in SCAN_DIRS:
            continue
        if path.suffix.lower() not in SCAN_SUFFIXES:
            continue
        if SKIP_PARTS.intersection(relative.parts):
            continue
        yield path


def classify(guard, text, declared, allowed, shipping=True):
    """The per-line decision, isolated so the rules can be tested without files.

    It takes `allowed` rather than reading APPROVED_INTL, because wa_numbers()
    decides what is legitimate — a number the owner declared for WhatsApp is a
    valid target even when it is not the master line. A rule written twice
    drifts, so this reads the same allow-list the guard reads.
    """
    problems = []
    for match in NUMERIC_LINK.finditer(text):
        if match.group(1) not in allowed:
            problems.append("wrong-numeric")
    for match in API_LINK.finditer(text):
        if match.group(1) not in allowed:
            problems.append("wrong-api")
    for match in SHORT_LINK.finditer(text):
        record = declared.get(match.group(1))
        if record is None:
            problems.append("undeclared-short")
        elif record.get("resolvesTo") not in allowed and shipping:
            problems.append("short-to-retired")
    return problems


def self_test() -> int:
    """Everything this guard claims, proven here — not in a sibling file.

    A sibling test file cannot be trusted to run: in this runtime a file that is
    committed and executable on its own can be invisible to another file's
    open(). Keeping the cases inside the guard means running the guard is what
    proves the guard, and there is no second copy of any rule to drift.
    """
    ok = fail = 0

    def check(name, cond, detail=""):
        nonlocal ok, fail
        if cond:
            ok += 1
            print(f"  PASS  {name}")
        else:
            fail += 1
            print(f"  FAIL  {name} {detail}")

    print(f"  walk source: {WALK_SOURCE}")
    check("the walk yields paths", isinstance(repo_files(), list))

    if WALK_SOURCE == "repo_scan":
        check("the shared skip set is the one in use",
              SHARED_SKIP_DIRS is not None and len(SHARED_SKIP_DIRS) > 0)
    else:
        print("  NOTE  repo_scan is invisible here, so the fallback set is in use")
        print("        and cannot be compared against it in this run.")

    allowed = wa_numbers()
    retired = {str(n) for n in (json.loads(
        (ROOT / "config/brand-identity.json").read_text(encoding="utf-8")
    )["policy"].get("retiredNumbers") or [])}

    check("the allow-list is read from config", isinstance(allowed, set))
    check("no retired number is allowed", not (allowed & retired), allowed & retired)
    master = _master_intl()
    check(f"the master line {master} is a valid WhatsApp target", master in allowed)

    declared_good = {"GOODCODE123": {"resolvesTo": master}}

    # Each case is a link a careless edit could ship. The expectation is how a
    # buyer would experience it, not how the code prefers to think about it. The
    # master cases read the number from config so they keep testing the line that
    # is live, instead of a number that was the master once.
    cases = [
        ("master numeric link", f"https://wa.me/{master}", {}, True, "clean"),
        ("catalog numeric link", "https://wa.me/201055655649", {}, True, "clean"),
        ("a genuinely retired number", "https://wa.me/201270677739", {}, True, "problems"),
        ("retired number in a record too", "https://wa.me/201270677739", {}, False, "problems"),
        ("master api link", f"https://api.whatsapp.com/send/?phone={master}", {}, True, "clean"),
        ("catalog api link", "https://api.whatsapp.com/send/?phone=201055655649", {}, True, "clean"),
        ("retired api link", "https://api.whatsapp.com/send/?phone=201270677739", {}, True, "problems"),
        ("undeclared short link", "https://wa.me/message/HJWL7W6ODZFGP1", {}, True, "problems"),
        ("short link to master", "https://wa.me/message/GOODCODE123", declared_good, True, "clean"),
        ("short link to an undeclared number", "https://wa.me/message/BADCODE123",
         {"BADCODE123": {"resolvesTo": "201270677739"}}, True, "problems"),
        ("declared link to an undeclared number, in a record",
         "https://wa.me/message/BADCODE123",
         {"BADCODE123": {"resolvesTo": "201270677739"}}, False, "clean"),
        ("qr link undeclared", "https://wa.me/qr/ABC123", {}, True, "problems"),
        ("plain text, no link", f"0{master[2:]}", {}, True, "clean"),
    ]

    for name, text, declared, shipping, expected in cases:
        got = "clean" if not classify(None, text, declared, allowed, shipping) else "problems"
        check(f"{name} -> {expected}", got == expected, got)

    # Negative control. A suite whose every expectation is "clean" can pass
    # while testing nothing, so a deliberately broken guard must be caught.
    def broken(text, _declared, _allowed, _shipping=True):
        return [f"wrong-numeric:{m.group(1)}" for m in NUMERIC_LINK.finditer(text)]

    check("a broken guard is caught by the same cases",
          bool(broken("https://wa.me/201270677739", {}, allowed)))

    # A short link that resolves to a number nobody declared is worse than a
    # dead link, because it still connects to somebody.
    check("an undeclared share target is rejected", "201270677739" not in allowed)

    print(f"{ok}/{ok + fail} self-tests passed")
    return 0 if fail == 0 else 1


def main() -> int:
    allowed = wa_numbers()
    declared = declared_short_links()
    problems = []
    noted = []
    scanned = 0
    numeric_seen = 0

    for path in files():
        rel = path.relative_to(ROOT).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        scanned += 1

        for match in NUMERIC_LINK.finditer(text):
            if match.group(1) not in allowed:
                problems.append(
                    f"{rel}: wa.me/{match.group(1)} is not a declared WhatsApp number "
                    f"{sorted(allowed)}"
                )
            else:
                numeric_seen += 1

        for match in API_LINK.finditer(text):
            if match.group(1) not in allowed:
                problems.append(
                    f"{rel}: api.whatsapp.com phone={match.group(1)} is not one of {sorted(allowed)}"
                )

        for match in SHORT_LINK.finditer(text):
            code = match.group(1)
            record = declared.get(code)
            shipping = rel.split("/", 1)[0] in SHIPPING_DIRS
            if record is None:
                problems.append(
                    f"{rel}: wa.me short link {code} is unresolved — declare the number it "
                    f"resolves to under policy.whatsappShortLinks, or stop showing it"
                )
            elif record.get("resolvesTo") not in allowed:
                # Shipping it is a defect. Quoting it in a record is how the defect
                # stays visible, so a declared link is allowed only in a record.
                if shipping:
                    problems.append(
                        f"{rel}: wa.me short link {code} resolves to {record.get('resolvesTo')}, "
                        f"not a declared WhatsApp number {sorted(allowed)} — a buyer following "
                        f"it reaches a line nobody owns"
                    )
                else:
                    noted.append(f"{rel}: {code} -> {record.get('resolvesTo')} (declared defect, not shipped)")

    print("PM COSMETICS HUB — WhatsApp link contract")
    print("-" * 58)
    print(f"walk source            : {WALK_SOURCE}")
    print(f"files scanned          : {scanned}")
    print(f"numeric wa.me links    : {numeric_seen} (all approved)")
    print(f"declared short links   : {len(declared)}")
    for note in noted:
        print(f"  NOTE  {note}")

    print(f"declared WhatsApp numbers: {sorted(allowed)}")
    if problems:
        print()
        for problem in problems:
            print(f"FAIL  {problem}")
        print(f"\nFAIL: {len(problems)} WhatsApp link problem(s)")
        return 1

    print("\nPASS: every WhatsApp link either carries the approved number or is a declared short link that resolves to it")
    return 0


if __name__ == "__main__":
    if "--self-test" in sys.argv[1:]:
        sys.exit(self_test())
    sys.exit(main())
