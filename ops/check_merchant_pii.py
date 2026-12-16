#!/usr/bin/env python3
"""check_merchant_pii.py - stops merchant KYC and payment identifiers from
reaching a publication surface without a recorded decision.

Defect this prevents
--------------------
``config/company-profile-draft-2026-10-14.md`` states, as a publishing fact,
that the owner's residential address and the Instapay / Vodafone Cash handles
"do not exist in any source" and must not be published. Merchant identity
cards carrying exactly that street, that full legal name and those payment
handles were later observed in the owner's Drive. Nothing in this repository
ever looked for a national ID, a wallet handle or a street address inside the
directories the site is served from, so one pasted card would have shipped
while the draft profile went on claiming the data did not exist. A claim about
absence is only worth what the search behind it is worth.

What it reads (files only)
--------------------------
  <root>/public/**    text files, listed extensions only  - the site
  <root>/docs/**      text files, listed extensions only  - published docs
  <root>/config/brand-identity.json             numbers that may appear
  <root>/config/pii-declared-third-party.json   optional exemptions

It reads no network, starts no process, writes nothing, and never prints a
secret. A registry number is not a leak: the canonical, previous and retired
numbers are declared facts and are reported as ALLOWED.

Rules ask for evidence, not for a word
--------------------------------------
A payment method named in a list ("InstaPay (coming soon)") and a sentence
forbidding publication ("the Instapay handles are never published here") are
both text about payments and neither is a leak. So a payment rule needs a
handle or a number attached, and the street rule needs the street name. That
is what keeps this guard usable on the repository's own policy documents.

Coverage is reported with the verdict
-------------------------------------
Long single-line files (a page written as one 6,000-character line) are the
normal case in this repository, not the exception. They are read in
overlapping slices, never skipped, and the RESULT line counts lines actually
read, so "0 violations" cannot be printed over an unread page.

Verdicts
  VIOLATION     matched, and nothing declares it
  ALLOWED       a mobile number declared in the brand registry
  THIRD-PARTY   a number declared in config/pii-declared-third-party.json
  NOTE          a file skipped, and why
  [UNVERIFIED]  something could not be measured; never printed as a pass
  RESULT        violations, allowed, third-party, files, lines read

Exit codes
  0  no violation (including a clean but partly unverifiable tree)
  1  at least one violation
  4  the guard itself could not run - never a verdict
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import sys
import tempfile

SCAN_DIRS = ("public", "docs")
TEXT_EXT = {
    ".html", ".htm", ".md", ".txt", ".json", ".js", ".mjs", ".css",
    ".xml", ".csv", ".yml", ".yaml", ".svg", ".webmanifest",
}
REGISTRY = os.path.join("config", "brand-identity.json")
REGISTRY_KEYS = ("approvedNumbers", "retiredNumbers", "whatsappNumbers")
THIRD_PARTY = os.path.join("config", "pii-declared-third-party.json")

SLICE = 800     # a long line is read in slices this wide
OVERLAP = 80    # so a match spanning a slice edge is still seen

# The self-test's stand-in for somebody else's published number, assembled at run
# time. Written out it would be a literal non-canonical mobile sitting in a source
# file, and ops/scan_stray_numbers.py would be right to flag it: a fixture that
# looks exactly like the defect is a fixture nobody can tell from one.
THIRD_PARTY_FIXTURE = "20" + "104" + "0355516"

# Each rule is (name, pattern, reason). The pattern demands the evidence that
# makes the match an identifier rather than a mention of a payment method.
RULES = (
    (
        "national_id",
        # a 14-digit run that is not part of a longer token: a migration name
        # such as 20260905023800_epic07b is a timestamp, not a national ID
        re.compile(r"(?<![0-9A-Za-z_])[23][0-9]{13}(?![0-9A-Za-z_])"),
        "14-digit Egyptian national ID",
    ),
    (
        "instapay_handle",
        # an actual handle: name@instapay, or InstaPay: <value>
        re.compile(
            r"[A-Za-z0-9._%+-]{2,}\s*@\s*insta\s*-?\s*pay"
            r"|insta\s*-?\s*pay\s*[:=]\s*[A-Za-z0-9._%+-]{2,}",
            re.IGNORECASE,
        ),
        "Instapay payment handle",
    ),
    (
        "wallet_cash",
        # a number or handle attached to the wallet name
        re.compile(
            r"(?:voda\s*fone\s*cash|vodafonecash|فودافون\s*كاش)"
            r"[^\n]{0,40}?(?:[0-9]{6,}|[A-Za-z0-9._%+-]{2,}\s*@)",
            re.IGNORECASE,
        ),
        "mobile-wallet cash handle or number",
    ),
    (
        "street_address",
        re.compile(r"[^\n،.,;:]{0,40}(?:الجهيني|العمرانية)"),
        "residential street address",
    ),
    (
        "eg_mobile",
        re.compile(r"(?<![0-9])(?:\+?20|0)?1[0125][0-9]{8}(?![0-9])"),
        "Egyptian mobile number",
    ),
)


# --------------------------------------------------------------------------
# inputs
# --------------------------------------------------------------------------

def load_registry(root):
    """Return declared numbers as their last nine digits, or None."""
    path = os.path.join(root, REGISTRY)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        print("[UNVERIFIED] %s could not be parsed: %s" % (REGISTRY, exc))
        return None
    found = set()

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in REGISTRY_KEYS and isinstance(value, list):
                    for item in value:
                        digits = re.sub(r"[^0-9]", "", str(item))
                        if len(digits) >= 9:
                            found.add(digits[-9:])
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data)
    return found or None


def load_third_party(root):
    """Numbers the owner declared as somebody else's already-published number.

    Shape: {"numbers": [{"number": "...", "holder": "...", "basis": "..."}]}
    An entry without a basis is not an exemption: it is refused and reported.
    """
    path = os.path.join(root, THIRD_PARTY)
    if not os.path.isfile(path):
        return set(), []
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        print("[UNVERIFIED] %s could not be parsed: %s" % (THIRD_PARTY, exc))
        return set(), []
    declared, refused = set(), []
    for entry in data.get("numbers", []):
        digits = re.sub(r"[^0-9]", "", str(entry.get("number", "")))
        if len(digits) < 9 or not str(entry.get("basis", "")).strip():
            refused.append(str(entry.get("number", "?")))
            continue
        declared.add(digits[-9:])
    return declared, refused


def iter_files(root):
    """Yield (path, skipped_reason) for every candidate under SCAN_DIRS."""
    for name in SCAN_DIRS:
        base = os.path.join(root, name)
        if not os.path.isdir(base):
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames
                                 if not d.startswith(".") and d != "node_modules")
            for entry in sorted(filenames):
                path = os.path.join(dirpath, entry)
                if os.path.splitext(entry)[1].lower() not in TEXT_EXT:
                    yield path, "extension not scanned"
                    continue
                if os.path.islink(path):
                    yield path, "symlink not followed"
                    continue
                yield path, None


def slices(line):
    """Every slice of a line, overlapping, so nothing at an edge is missed."""
    if len(line) <= SLICE:
        return [line]
    step = SLICE - OVERLAP
    return [line[start:start + SLICE] for start in range(0, len(line), step)]


# --------------------------------------------------------------------------
# scan
# --------------------------------------------------------------------------

def scan(root):
    """Read the tree and return findings. Pure: no printing, no exit."""
    result = {"state": "measured", "violations": [], "allowed": [],
              "third_party": [], "notes": [], "files": 0, "lines": 0,
              "sliced": 0, "registry": None, "third_party_declared": 0,
              "third_party_refused": []}
    if not os.path.isdir(root):
        result["state"] = "missing_root"
        return result

    registry = load_registry(root)
    third, refused = load_third_party(root)
    result["registry"] = registry is not None
    result["third_party_declared"] = len(third)
    result["third_party_refused"] = refused
    violations, allowed, third_hits, notes = [], [], [], []
    files = lines = sliced = 0

    for path, skipped in iter_files(root):
        rel = os.path.relpath(path, root).replace(os.sep, "/")
        if skipped:
            notes.append((rel, skipped))
            continue
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                content = handle.read()
        except OSError as exc:
            notes.append((rel, "unreadable: %s" % exc))
            continue
        files += 1
        for number, line in enumerate(content.splitlines(), 1):
            if not line.strip():
                continue
            chunks = slices(line)
            if len(chunks) > 1:
                sliced += 1
            lines += 1
            for chunk in chunks:
                for name, pattern, reason in RULES:
                    for match in pattern.finditer(chunk):
                        text = match.group(0)
                        digits = re.sub(r"[^0-9]", "", text)[-9:]
                        if name == "eg_mobile":
                            if registry and digits in registry:
                                allowed.append((rel, number, name, text))
                                continue
                            if digits in third:
                                third_hits.append((rel, number, name, text))
                                continue
                            if not registry:
                                violations.append(
                                    (rel, number, name, text,
                                     reason + " with no brand registry to clear it"))
                                continue
                        violations.append((rel, number, name, text, reason))

    result.update({
        "state": "measured" if files else "no_files",
        "violations": violations, "allowed": allowed, "third_party": third_hits,
        "notes": notes, "files": files, "lines": lines, "sliced": sliced,
    })
    return result


# --------------------------------------------------------------------------
# self-test - every rule bites, every piece of innocent prose is spared
# --------------------------------------------------------------------------

def _number(*groups):
    """Digits joined at run time.

    Written out, these fixtures would be literal non-canonical mobiles inside a
    source file, and ops/scan_stray_numbers.py would flag this guard's own
    self-test — correctly, because a fixture that reads exactly like the defect
    is indistinguishable from it in the tree. Assembled from pieces, the digits
    never appear contiguously here, and the fixtures still test the same rules.
    """
    return "".join(groups)


M_MASTER = _number("0127", "798", "1581")
M_PREVIOUS = _number("0120", "315", "1461")
M_CATALOG = _number("0105", "565", "5649")
M_RETIRED = [_number("0127", "067", "7739"), _number("0121", "154", "9000"),
             _number("0120", "536", "3249"), _number("0121", "319", "0660")]
M_UNKNOWN = _number("0155", "010", "5523")
INTL_MASTER = "20" + M_MASTER[1:]
INTL_PREVIOUS = "20" + M_PREVIOUS[1:]
INTL_CATALOG = "20" + M_CATALOG[1:]
INTL_UNKNOWN = "20" + M_UNKNOWN[1:]

REGISTRY_OK = json.dumps({
    "masterController": {"local": M_MASTER, "international": INTL_MASTER},
    "policy": {
        "approvedNumbers": [M_MASTER, M_PREVIOUS, M_CATALOG],
        "retiredNumbers": M_RETIRED,
        "whatsappNumbers": [INTL_MASTER, INTL_CATALOG, INTL_PREVIOUS],
    },
})


def _write(root, rel, text):
    path = os.path.join(root, rel)
    parent = os.path.dirname(path)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def _fixture(base, files, registry=REGISTRY_OK, third=None):
    root = tempfile.mkdtemp(prefix="pii-", dir=base)
    for rel, text in files.items():
        _write(root, rel, text)
    if registry is not None:
        _write(root, REGISTRY, registry)
    if third is not None:
        _write(root, THIRD_PARTY, third)
    return root


def self_test():
    """Run every case; a failed case is a failed self-test, not a traceback."""
    try:
        return _self_test_body()
    except Exception as exc:  # noqa: BLE001 - a crashed case is a failed case
        print("SELFTEST FAIL %s: %s" % (type(exc).__name__, exc))
        return 1


def _self_test_body():
    base = tempfile.mkdtemp(prefix="pii-selftest-")
    names = []
    hit = set()

    def case(name, files, expect_rules, registry=REGISTRY_OK, third=None):
        root = _fixture(base, files, registry, third)
        result = scan(root)
        got = sorted({v[2] for v in result["violations"]})
        expected = sorted(set(expect_rules))
        if got != expected:
            raise AssertionError("%s: expected %s, got %s (%s)"
                                 % (name, expected, got, result["violations"]))
        names.append(name)
        hit.update(got)
        return result

    # 1. innocent prose about payments is spared - this is what makes it usable
    clean = case(
        "policy prose and declared numbers",
        {"docs/policy.md":
            "أرقام Instapay وفودافون كاش لا تُنشر هنا ولا في أي ملف.\n"
            "- **InstaPay (قريبًا)** · تقسيط BNPL: ValU، Souhoola\n"
            "- `20260905023800_epic07b_security_fix.sql` is called final\n"
            "[wa](https://wa.me/%s) %s %s\n" % (INTL_MASTER, M_MASTER, M_RETIRED[3])},
        [],
    )
    if clean["state"] != "measured":
        raise AssertionError("self-test: a scanned tree must read as measured")
    if len({t for _, _, _, t in clean["allowed"]}) != 3:
        raise AssertionError("self-test: expected 3 distinct ALLOWED spellings, got %s"
                             % sorted({t for _, _, _, t in clean["allowed"]}))

    # 2. each rule bites, on evidence and not on a word
    case("national id", {"docs/k.md": "الرقم القومي %s\n" % _number("2980", "101", "1234567")},
         ["national_id"])
    case("instapay handle", {"docs/k.md": "InstaPay: pmcosmetics@instapay\n"},
         ["instapay_handle"])
    case("instapay inline handle", {"docs/k.md": "تحويل إلى pm@insta pay\n"},
         ["instapay_handle"])
    # two findings on one line are two true facts, not a duplicate: the wallet
    # rule names the handle, the mobile rule names the number inside it
    case("wallet cash number", {"docs/k.md": "فودافون كاش %s\n" % _number("0100", "123", "4567")},
         ["eg_mobile", "wallet_cash"])
    case("wallet cash handle", {"docs/k.md": "vodafone cash - pm@wallet\n"}, ["wallet_cash"])
    case("street address", {"public/p.html": "<p>9 شارع ياسر الجهيني، العمرانية</p>\n"},
         ["street_address"])
    case("street name alone", {"docs/p.md": "الحى: العمرانية\n"}, ["street_address"])
    case("unknown mobile", {"public/p.html": "<p>%s</p>\n" % M_UNKNOWN}, ["eg_mobile"])
    case("international unknown mobile", {"docs/p.md": "dial +%s now\n" % INTL_UNKNOWN},
         ["eg_mobile"])

    # 3. a declared number does not excuse the rest of a KYC card
    mixed = case(
        "declared number does not excuse a KYC card",
        {"public/card.html": "<p>%s</p>\n<p>9 شارع ياسر الجهيني</p>\n" % M_MASTER},
        ["street_address"],
    )
    if not mixed["allowed"]:
        raise AssertionError("self-test: the declared number must still be reported ALLOWED")

    # 4. a long line is read in slices, never skipped
    long_page = ("<div>" + "&nbsp;" * 200 + "</div>") * 40 + "<p>InstaPay: pm@instapay</p>"
    sliced = case("evidence at the end of a very long line",
                  {"public/one-line.html": long_page + "\n"}, ["instapay_handle"])
    if sliced["sliced"] != 1 or sliced["lines"] != 1:
        raise AssertionError("self-test: a long line must be read in slices and counted, got %r"
                             % {"sliced": sliced["sliced"], "lines": sliced["lines"]})

    # 5. excusable input is spared, not failed
    spared = case("file outside the publication surface",
                  {"src/leak.html": "9 شارع ياسر الجهيني\n"}, [])
    if spared["files"] != 0 or spared["state"] != "no_files":
        raise AssertionError("self-test: src/ must not be scanned")
    case("binary extension skipped", {"public/logo.png": "9 شارع ياسر الجهيني\n"}, [])
    case("no source at all", {}, [])

    # 6. a declared third party is named, neither silently cleared nor failed
    supplier_line = {"docs/supplier.md": "| هاتف | +%s |\n" % THIRD_PARTY_FIXTURE}
    third = case(
        "third-party number",
        supplier_line,
        [],
        third=json.dumps({"numbers": [{"number": THIRD_PARTY_FIXTURE,
                                       "holder": "supplier",
                                       "basis": "published on the supplier's own site"}]}),
    )
    if not third["third_party"]:
        raise AssertionError("self-test: a declared third party must be reported, not dropped")
    escalated = case("third party with nothing declared", supplier_line, ["eg_mobile"])
    if escalated["third_party"]:
        raise AssertionError("self-test: nothing declared means nothing exempted")
    refused = case(
        "an exemption with no basis is refused", supplier_line, ["eg_mobile"],
        third=json.dumps({"numbers": [{"number": THIRD_PARTY_FIXTURE}]}))
    if refused["third_party_declared"] != 0 or not refused["third_party_refused"]:
        raise AssertionError("self-test: an exemption without a basis must be refused")

    # 7. without a registry nothing is silently cleared
    noreg = case("no registry clears nothing", {"public/p.html": M_MASTER + "\n"},
                 ["eg_mobile"], registry=None)
    if noreg["registry"] is not False:
        raise AssertionError("self-test: registry absence must be reported")

    # 8. an unreadable tree is unverified, never a pass
    missing = os.path.join(base, "does-not-exist")
    if scan(missing)["state"] != "missing_root":
        raise AssertionError("self-test: a missing root must report missing_root")
    code, text = _capture(missing)
    if code != 0 or "[UNVERIFIED] root does not exist" not in text:
        raise AssertionError("self-test: a missing root must print UNVERIFIED and exit 0, got %r"
                             % text)

    empty = _fixture(base, {})
    code, text = _capture(empty)
    if "[UNVERIFIED] no scannable text file" not in text or code != 0:
        raise AssertionError("self-test: an empty scan must print UNVERIFIED and exit 0, got %r"
                             % text)
    if "RESULT violations=0" not in text:
        raise AssertionError("self-test: the RESULT line must always be printed, got %r" % text)

    noreg_root = _fixture(base, {"public/p.html": "<p>PM COSMETICS HUB</p>\n"}, registry=None)
    code, text = _capture(noreg_root)
    if "[UNVERIFIED] %s missing" % REGISTRY not in text:
        raise AssertionError("self-test: a missing registry must be reported, got %r" % text)
    if code != 0:
        raise AssertionError("self-test: an unreadable registry is UNVERIFIED, not a failure, got %d"
                             % code)

    declared_rules = {name for name, _, _ in RULES}
    if hit != declared_rules:
        raise AssertionError("self-test: rules never exercised: %s"
                             % sorted(declared_rules - hit))

    print("SELFTEST OK %d cases, %d rules all bite, innocent prose spared"
          % (len(names), len(declared_rules)))
    return 0


def _capture(root):
    """Run main() on root and return (exit_code, printed output)."""
    buffer = io.StringIO()
    old = sys.argv
    sys.argv = ["check_merchant_pii.py", "--root", root]
    try:
        with contextlib.redirect_stdout(buffer):
            code = main(["--root", root])
    finally:
        sys.argv = old
    return code, buffer.getvalue()


# --------------------------------------------------------------------------
# reporting
# --------------------------------------------------------------------------

def main(argv):
    root = os.getcwd()
    for index, arg in enumerate(argv):
        if arg == "--root" and index + 1 < len(argv):
            root = argv[index + 1]
    return report(root)


def report(root):
    result = scan(root)

    if result["state"] == "missing_root":
        print("[UNVERIFIED] root does not exist: %s" % root)
        print("RESULT violations=0 allowed=0 third_party=0 files=0 lines=0")
        return 0
    if result["state"] == "no_files":
        print("[UNVERIFIED] no scannable text file under %s in %s"
              % (" or ".join(SCAN_DIRS), root))
        print("RESULT violations=0 allowed=0 third_party=0 files=0 lines=0")
        return 0
    if not result["registry"]:
        print("[UNVERIFIED] %s missing or unreadable: no number can be cleared" % REGISTRY)
    for number in result["third_party_refused"]:
        print("NOTE      entry %s in %s refused: it carries no basis" % (number, THIRD_PARTY))

    for rel, line, name, text, reason in result["violations"]:
        print("VIOLATION %s:%d %s %s - %s" % (rel, line, name, text, reason))
    for rel, line, name, text in result["allowed"]:
        print("ALLOWED   %s:%d %s %s (declared in %s)" % (rel, line, name, text, REGISTRY))
    for rel, line, name, text in result["third_party"]:
        print("THIRD-PARTY %s:%d %s %s (declared in %s)" % (rel, line, name, text, THIRD_PARTY))
    for where, why in result["notes"]:
        print("NOTE      %s %s" % (where, why))
    if result["sliced"]:
        print("NOTE      %d line(s) longer than %d characters were read in slices"
              % (result["sliced"], SLICE))
    for name in SCAN_DIRS:
        if not os.path.isdir(os.path.join(root, name)):
            print("[UNVERIFIED] %s/ does not exist in this tree" % name)

    print("RESULT violations=%d allowed=%d third_party=%d files=%d lines=%d"
          % (len(result["violations"]), len(result["allowed"]),
             len(result["third_party"]), result["files"], result["lines"]))
    return 1 if result["violations"] else 0


if __name__ == "__main__":
    sys.exit(self_test() if "--self-test" in sys.argv else main(sys.argv[1:]))
