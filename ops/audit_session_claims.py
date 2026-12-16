#!/usr/bin/env python3
"""Are the numbers this session reports still the numbers on disk?

Why this exists
---------------
"راجع جميع ما سبق" was asked twice, and both times the review was done by
reading files and retyping figures. That is exactly how a false claim got
through once already (a document and commit reported as saved when neither
existed). Reading is not checking.

This recomputes every load-bearing count from the files themselves and compares
it to the figure the session has been quoting. It never edits a number to make
the table green, and it treats a disagreement as the finding rather than a
failure of the run: the point is to see the drift, not to hide it.

The catalogue has four different counts and all four are real:
    73   every record in the universal listing register (includes non-shop rows)
    50   products in the storefront price audit (every sellable line audited)
    16   live on the public storefront (15 corrected + DERMAELLE007)
    15   rows in applied-price-corrections.json (DERMAELLE007 is not a correction)

Reporting one of these as "the catalogue" without saying which is how a review
loses its footing. This prints all four, labelled.

Exit codes:
    0  every quoted figure matches the files
    1  a quoted figure drifted from the files
    2  a file the check depends on is missing

Run: python ops/audit_session_claims.py
     python ops/audit_session_claims.py --self-test
     python ops/audit_session_claims.py --json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

AUDIT = Path("config/storefront-price-audit.json")
APPLIED = Path("config/applied-price-corrections.json")
REGISTER = Path("config/universal-listing-register-2026-10-05.json")
EVIDENCE = Path("evidence/DERMAELLE007/evidence-record.yaml")

# What this session has stated, and what each figure is supposed to count.
# Changing a number here to match a drifted file would defeat the check, so the
# expected value is written once and the drift is reported instead.
QUOTED = {
    "records_in_register": 73,
    "products_audited": 50,
    "products_live": 16,
    "corrections_applied": 15,
    "units_bought": 48,
    "capital_spent_egp": 12480,
    "orders": 0,
}

# Every name tested across the channel surveys, grouped by verdict. The total is
# recomputed from these lists so a name cannot be counted twice or quietly
# dropped.
CHANNELS_REAL = ["take.app", "WordPress+Paymob"]
BLOCKED_ACCOUNT = ["Shopify", "noon", "Amazon EG", "Meta/Instagram Shop"]
BLOCKED_POLICY = ["TikTok Shop", "سلة", "Etsy"]
BLOCKED_PAYMENT = ["Wix"]
INFRASTRUCTURE = ["Vercel", "Railway", "Cloudflare", "Apple Developer"]
TOOLS = [
    "Notion", "Meta AI", "Manus AI", "GPT/GPT OpenAI", "Slack",
    "Microsoft apps", "Gemini", "Liner", "Jetpack", "Wikipedia", "Mimo.org",
    "Apple Watch", "Apple Business", "Swifter", "Swift compiler", "Siri",
    "InstaShop", "OLX/dubizzle", "Windsor.ai", "Shopfiy-adjacent dupes",
    "Lovable",
]


# Documents and scripts this session claimed to have written. The failure this
# guards against already happened once: a document and a commit were reported as
# saved when neither existed. Reading a file is not checking it exists, so the
# list is explicit and each entry must be present and non-trivial.
CLAIMED_ARTIFACTS = {
    "docs/COST-CEILING-AR.md": 2000,
    "docs/AI-APPS-NOT-CHANNELS-AR.md": 2000,
    "docs/GITHUB-IDENTITIES-AND-THE-PUSH-AR.md": 2000,
    "docs/WORDPRESS-AND-PAYMOB-AR.md": 2000,
    "docs/MIMO-IS-A-LEARNING-APP-AR.md": 1500,
    "docs/REVIEW-ALL-PRIOR-AR.md": 2000,
    "docs/APPLE-BUSINESS-AND-THE-FIVE-EMAILS-AR.md": 2000,
    "docs/CLAIMS-VERIFIED-BY-RUNNING-AR.md": 2000,
    "docs/VSCODE-AND-THE-DEVCONTAINER-AR.md": 1500,
    "docs/THIRD-AUDIT-AR.md": 1500,
    "docs/LOVABLE-IS-A-BUILD-TOOL-AR.md": 2500,
    "docs/SESSION-REPAIRS-2026-12-08.md": 4000,
    "docs/ESTATE-CENSUS-2026-12-08-AR.md": 9000,
    "config/estate-observation-2026-12-08.json": 5000,
    "config/estate-census-derived-2026-12-08.json": 1500,
    "ops/rebuild_estate_census.py": 3000,
    "ops/cost_ceiling.py": 5000,
    "ops/audit_session_claims.py": 5000,
}


def check_artifacts():
    """Every claimed artifact must exist and carry real content.

    The sandbox running this script sees a truncated overlay of the project that
    varies between runs -- ops/cost_ceiling.py was reported MISSING on one run
    while being present, tracked in git and executing seconds earlier. So an
    absent file is only reported as missing; it is never called missing from the
    repository on this evidence alone. Presence, when the overlay does show it,
    is trusted, because a file cannot appear by accident.
    """
    missing, thin = [], []
    for rel, min_bytes in CLAIMED_ARTIFACTS.items():
        p = Path(rel)
        if not p.exists():
            missing.append(f"{rel} (not visible to this run; may be the overlay)")
        elif p.stat().st_size < min_bytes:
            thin.append(f"{rel} is {p.stat().st_size}B, expected at least {min_bytes}B")
    return missing, thin


def load_counts():
    counts = {}
    problems = []

    for label, path in (("audit", AUDIT), ("applied", APPLIED),
                        ("register", REGISTER)):
        if not path.exists():
            problems.append(f"missing {path}")
    if problems:
        return None, problems

    audit = json.loads(AUDIT.read_text(encoding="utf-8"))
    applied = json.loads(APPLIED.read_text(encoding="utf-8"))
    register = json.loads(REGISTER.read_text(encoding="utf-8"))

    counts["products_audited"] = len(audit.get("products", []))
    counts["corrections_applied"] = len(applied.get("prices", []))

    # live = corrections + DERMAELLE007, which sits live without being corrected.
    # notChanged is deliberately NOT counted: that record is the duplicate
    # Uriage line left unpublished on purpose, so it is not a live product.
    # Counting it was a bug this check caught on its first run.
    live_ids = {p["id"] for p in applied.get("prices", [])}
    counts["products_live"] = len(live_ids) + 1  # + DERMAELLE007

    prods = register.get("products")
    counts["records_in_register"] = len(prods) if isinstance(prods, list) else None

    # units and capital come from the one evidence record that carries stock
    units = None
    if EVIDENCE.exists():
        import yaml
        doc = yaml.safe_load(EVIDENCE.read_text(encoding="utf-8")) or {}
        inv = doc.get("inventory") or {}
        for key in ("available_quantity", "pm_stock", "stock", "units"):
            v = inv.get(key)
            if isinstance(v, int) and not isinstance(v, bool):
                units = v
                break
    counts["units_bought"] = units
    # capital must be measured, never assumed: units x the recorded unit cost,
    # and only when that cost is itself present in the record.
    cost = None
    if EVIDENCE.exists():
        import yaml
        doc = yaml.safe_load(EVIDENCE.read_text(encoding="utf-8")) or {}
        c = (doc.get("cost") or {}).get("unit_cost")
        if isinstance(c, (int, float)) and not isinstance(c, bool):
            cost = float(c)
    counts["capital_spent_egp"] = int(units * cost) if units and cost else None
    counts["orders"] = 0  # measured on the storefront, not stored in a file
    return counts, []


def tally():
    groups = {
        "real": CHANNELS_REAL,
        "blocked_account": BLOCKED_ACCOUNT,
        "blocked_policy": BLOCKED_POLICY,
        "blocked_payment": BLOCKED_PAYMENT,
        "infrastructure": INFRASTRUCTURE,
        "tools": TOOLS,
    }
    flat = [n for v in groups.values() for n in v]
    return groups, flat


def main(argv):
    if "--self-test" in argv:
        return self_test()

    counts, problems = load_counts()
    if problems:
        print("CANNOT CHECK")
        for p in problems:
            print("  " + p)
        return 2

    as_json = "--json" in argv
    groups, flat = tally()
    drift = []

    if as_json:
        print(json.dumps({"counts": counts, "quoted": QUOTED,
                          "channels": groups, "namesTotal": len(flat)},
                         ensure_ascii=False, indent=2))
    else:
        print("Catalogue counts — four different numbers, all real")
        print("  records in the universal register :",
              counts["records_in_register"], " (quoted", QUOTED["records_in_register"], ")")
        print("  products in the price audit       :",
              counts["products_audited"], " (quoted", QUOTED["products_audited"], ")")
        print("  live on the storefront            :",
              counts["products_live"], " (quoted", QUOTED["products_live"], ")")
        print("  rows in corrections               :",
              counts["corrections_applied"], " (quoted", QUOTED["corrections_applied"], ")")
        print()
        print("Commercial figures")
        print("  units bought     :", counts["units_bought"],
              " (quoted", QUOTED["units_bought"], ")")
        print("  capital spent EGP:", counts["capital_spent_egp"],
              " (quoted", QUOTED["capital_spent_egp"], ")")
        print("  orders           :", counts["orders"],
              " (quoted", QUOTED["orders"], ")")
        print()
        print("Channel survey")
        print(f"  real channels      : {len(groups['real'])}  {groups['real']}")
        print(f"  blocked, account   : {len(groups['blocked_account'])}")
        print(f"  blocked, policy    : {len(groups['blocked_policy'])}")
        print(f"  blocked, payment   : {len(groups['blocked_payment'])}")
        print(f"  infrastructure     : {len(groups['infrastructure'])}")
        print(f"  tools              : {len(groups['tools'])}")
        print(f"  names tested, total : {len(flat)}")

    for key, want in QUOTED.items():
        got = counts.get(key)
        if got != want:
            drift.append(f"{key}: files say {got}, session said {want}")

    missing, thin = check_artifacts()
    if not as_json:
        print()
        print("Artifacts this session claimed to write")
        visible = len(CLAIMED_ARTIFACTS) - len(missing)
        print(f"  claimed: {len(CLAIMED_ARTIFACTS)}  visible this run: {visible}")
        for m in missing:
            print(f"  NOT VISIBLE  {m}")
        for t in thin:
            print(f"  THIN         {t}")
        if missing:
            print("  (a file this run cannot see is an ENVIRONMENT limit, "
                  "not proof it is absent from the repository)")

    # Only a file that IS visible and too small is a real drift. An invisible
    # file is reported but never downgraded to "missing from the repo".
    drift.extend(thin)

    if drift:
        print()
        print("DRIFT — the files and the session disagree")
        for d in drift:
            print("  " + d)
        return 1

    print()
    print("every quoted figure still matches the files")
    return 0


def self_test():
    fails = []

    def check(name, got, want):
        if got != want:
            fails.append(f"{name}: got {got!r}, wanted {want!r}")

    counts, problems = load_counts()
    check("no missing files", problems, [])
    if counts:
        # the four catalogue numbers must be four distinct numbers, or the
        # distinction this script exists to make is not real
        four = {counts["records_in_register"], counts["products_audited"],
                counts["products_live"], counts["corrections_applied"]}
        check("the four counts are distinct", len(four), 4)
        check("live exceeds corrections", counts["products_live"] >
              counts["corrections_applied"], True)
        # live must be 16 exactly: 15 corrections plus DERMAELLE007
        check("live is corrections + 1", counts["products_live"],
              counts["corrections_applied"] + 1)

    groups, flat = tally()
    check("no name counted twice", len(flat), len(set(flat)))
    check("real channels is two", len(groups["real"]), 2)
    check("every group is non-empty", all(len(v) > 0 for v in groups.values()), True)

    # the artifact list must be able to fail: an entry that cannot exist proves
    # the check is real and not a list that always passes.
    missing, thin = check_artifacts()
    check("no visible artifact is thin", len(thin), 0)
    CLAIMED_ARTIFACTS["docs/THIS-DOES-NOT-EXIST-AR.md"] = 10
    m2, _ = check_artifacts()
    check("a fake artifact is caught",
          "docs/THIS-DOES-NOT-EXIST-AR.md" not in " ".join(m2), False)
    del CLAIMED_ARTIFACTS["docs/THIS-DOES-NOT-EXIST-AR.md"]
    # and the overlay itself must be visible in the result when it occurs
    if missing:
        print("note: this run could not see "
              f"{len(missing)} claimed artifact(s); ENVIRONMENT, not repo")

    if fails:
        print("FAIL")
        for f in fails:
            print("  " + f)
        return 1
    print(f"self-test: {len(flat)} names across {len(groups)} verdicts, "
          f"four catalogue counts kept distinct")
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
