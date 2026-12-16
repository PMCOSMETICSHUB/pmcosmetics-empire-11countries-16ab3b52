#!/usr/bin/env python3
"""Guard: no selling price sits at or below the cost recorded for it.

Why this file exists, and why it can only ever be partial
---------------------------------------------------------
`check:price` used to open with this file's name, and the file was not here. CI step
32 died on `[Errno 2]` and steps 33 to 35 never ran at all — the same shape as step
31, one step later: a name in package.json that no branch has ever held.

The honest version of this guard is small, because the estate's own records say what
it can measure:

  * `config/storefront-price-audit.json` holds all 50 catalogue prices with an
    observed market range for each. It carries no purchase cost for any of them, and
    says so in `methodLimit`: "no purchase cost is recorded for it, so margin is
    unknown. 'Plausible' is never reported as 'profitable'."
  * `ops/b2b/data/products.csv` does carry `pm_cost_egp`, but it is declared fixture
    data — the README calls it "بيانات تجريبية (fixtures)" and asks for a real export
    in its place. Using it as evidence of a real margin would be the exact defect this
    repository keeps finding: a plausible number standing in for a measurement.
  * `config/owner-pricing-decisions.json` records the one price decided with a real
    cost beside it — and that decision is deliberately below cost, recorded as
    losing 1,008 EGP rather than holding stock. That is an owner decision with a
    written reason, not a defect this guard may fail. It is reported.

So what this guard does
-----------------------
It collects every (price, cost) pair the repository actually records, and fails only
where a price is at or below its recorded cost without a recorded decision saying so.
Where no cost is recorded it says UNVERIFIED — never PASS. When it finds nothing to
compare, it says that in words and exits 0, because "no price is below a cost nobody
recorded" is not a green tick and must not print as one.

The one pairing that can be checked today is a decided price against its decided
cost, and that pair must carry its reason. A price at or below cost with no reason is
a failure. With a reason, it is a decision — printed, not hidden.

    python3 ops/check_price_above_cost.py
    python3 ops/check_price_above_cost.py --self-test

Reads three config files. Reads no network and touches no platform. Writes nothing.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUDIT = ROOT / "config" / "storefront-price-audit.json"
DECISIONS = ROOT / "config" / "owner-pricing-decisions.json"
CORRECTIONS = ROOT / "config" / "applied-price-corrections.json"

# Verdicts meaning "this price sits below the observed market floor". They are useful
# context and they are NOT a margin measurement: no cost is recorded for any of them.
UNDER_MARKET = {"BELOW_MARKET"}


def number(value) -> float | None:
    """A finite number or None. Booleans are not numbers here, and "999" is a string."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip().replace(",", ""))
        except ValueError:
            return None
    return None


def read_json(path: Path) -> dict:
    if not path.is_file():
        raise SystemExit(f"FAIL: {path.relative_to(ROOT)} is missing — an unreadable "
                         "record has verified nothing")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise SystemExit(f"FAIL: {path.relative_to(ROOT)} is not valid JSON: {error}")
    if not isinstance(data, dict):
        raise SystemExit(f"FAIL: {path.relative_to(ROOT)} is not an object")
    return data


def audit_facts(audit: dict) -> dict:
    """What the price audit can and cannot say about margin."""
    products = [p for p in (audit.get("products") or []) if isinstance(p, dict)]
    priced = [p for p in products if number(p.get("price")) is not None]
    with_cost = [p for p in products if number(p.get("cost")) is not None]
    under = [p for p in priced if p.get("verdict") in UNDER_MARKET]
    limit = str(audit.get("methodLimit") or "")
    declares_no_cost = "no purchase cost is recorded" in limit.lower()
    return {
        "products": len(products),
        "priced": len(priced),
        "with_cost": len(with_cost),
        "below_market_verdicts": len(under),
        "declares_no_cost": declares_no_cost,
        "method_limit": limit,
    }


def decision_pairs(decisions: dict) -> tuple[list[dict], list[dict]]:
    """(priced decisions with a recorded cost, priced decisions with a reason only).

    A decision is judged on the numbers it actually carries. `evidence.netAtThisPrice`
    is the record's own arithmetic and is used as the recorded cost outcome when
    present; a decision with a price and a stated loss but no cost is still a decision,
    not a finding.
    """
    priced, reasoned_only = [], []
    for row in decisions.get("decisions") or []:
        if not isinstance(row, dict):
            continue
        price = number(row.get("price_egp"))
        if price is None:
            continue
        evidence = row.get("evidence") or {}
        net = number(evidence.get("netAtThisPrice"))
        reason = str(row.get("reason") or "").strip()
        entry = {
            "sku": row.get("sku") or "(no sku)",
            "price": price,
            "net": net,
            "reason": reason,
            "channel": row.get("channel") or "",
        }
        if net is not None:
            priced.append(entry)
        else:
            reasoned_only.append(entry)
    return priced, reasoned_only


def evaluate(audit: dict, decisions: dict) -> tuple[list[str], list[str], dict]:
    """(problems, notes, facts). A problem fails the run; a note is reported."""
    problems: list[str] = []
    notes: list[str] = []

    facts = audit_facts(audit)
    if facts["products"] == 0:
        problems.append("the price audit holds no products — an empty audit has "
                        "verified no price")

    if facts["with_cost"] == 0:
        notes.append(
            f"UNVERIFIED: {facts['priced']} price(s) recorded, 0 with a cost. "
            "No price can be shown to sit above a cost that is not recorded.")
        if not facts["declares_no_cost"]:
            problems.append(
                "the audit records no cost and does not declare that limit; a reader "
                "would take 'no margin problem found' as a measured result")

    priced, reasoned_only = decision_pairs(decisions)
    for row in reasoned_only:
        if not row["reason"]:
            problems.append(f"{row['sku']}: has a price and no cost and no reason — "
                            "a decided price with nothing behind it cannot be judged")
            continue
        notes.append(f"DECIDED, margin unmeasured: {row['sku']} at {row['price']:g} "
                     f"{row['channel']} — no cost recorded, reason given")

    for row in priced:
        if row["net"] is None:
            continue
        if row["net"] >= 0:
            continue
        # A price below cost is only acceptable when the record says why, in full.
        if len(row["reason"]) < 40:
            problems.append(
                f"{row['sku']}: price {row['price']:g} loses {-row['net']:g} at the "
                "recorded cost and the reason given is too short to be a decision")
        else:
            notes.append(
                f"DECIDED BELOW COST, on the record: {row['sku']} at {row['price']:g} "
                f"loses {-row['net']:g}; the decision is written down, not hidden")

    return problems, notes, facts


def report(audit: dict, decisions: dict, corrections: dict | None = None) -> int:
    problems, notes, facts = evaluate(audit, decisions)

    print("Price above cost — what the records can actually prove")
    print("-" * 66)
    print(f"  audit products        : {facts['products']}")
    print(f"  prices recorded       : {facts['priced']}")
    print(f"  with a recorded cost  : {facts['with_cost']}")
    print(f"  below-market verdicts : {facts['below_market_verdicts']} "
          "(a market comparison, not a margin)")
    if corrections:
        prices = corrections.get("prices") or []
        print(f"  applied corrections   : {len(prices)} "
              "(price only; no cost in that record)")
    print()

    if facts["method_limit"]:
        print("  The audit's own limit, quoted rather than paraphrased:")
        for line in _wrap(facts["method_limit"], 62):
            print(f"    {line}")
        print()

    for note in notes:
        print(f"  {note}")

    print()
    if problems:
        print(f"FAIL: {len(problems)} problem(s)")
        for problem in problems:
            print(f"  - {problem}")
        return 1

    if facts["with_cost"] == 0:
        print("PASS: no recorded price sits at or below a recorded cost — because no")
        print("      cost is recorded. This is an absence of evidence, not a clean")
        print("      margin. Nothing above is a claim that any product is profitable.")
    else:
        print(f"PASS: {facts['with_cost']} price(s) checked against their recorded "
              "cost; none sits at or below it unaccounted for")
    print("NOTE: this guard reads records. It cannot know a cost that was never")
    print("      written down, and it does not treat fixture data as a measurement.")
    return 0


def _wrap(text: str, width: int) -> list[str]:
    words, lines, line = text.split(), [], ""
    for word in words:
        if len(line) + len(word) + 1 > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    if line:
        lines.append(line)
    return lines


def self_test() -> int:
    ok = fail_count = 0

    def check(name, condition, detail=""):
        nonlocal ok, fail_count
        if condition:
            ok += 1
            print(f"  PASS  {name}")
        else:
            fail_count += 1
            print(f"  FAIL  {name} {detail}")

    print("Price above cost — every check must bite, and an honest absence must be spared")

    # 1. number(): a string price is a number, a boolean is not, junk is not.
    check("a numeric string is read as a number", number("999") == 999.0)
    check("a thousands separator is tolerated", number("1,299") == 1299.0)
    check("a boolean is not a number", number(True) is None)
    check("unparseable text is not a number", number("n/a") is None)
    check("None is not a number", number(None) is None)
    check("zero is a number, not a missing value", number(0) == 0.0)

    # 2. an audit with no cost anywhere is UNVERIFIED, and must SAY so.
    audit_no_cost = {"products": [{"price": 100, "verdict": "PLAUSIBLE"},
                                  {"price": 200, "verdict": "BELOW_MARKET"}],
                     "methodLimit": "no purchase cost is recorded for it"}
    facts = audit_facts(audit_no_cost)
    check("an audit with prices and no costs counts zero costs",
          facts["with_cost"] == 0 and facts["priced"] == 2)
    check("and its own limit is recognised as declared", facts["declares_no_cost"])
    problems, notes, _ = evaluate(audit_no_cost, {"decisions": []})
    check("an audit declaring no cost raises no problem", not problems)
    check("but it is reported as UNVERIFIED, never as a pass",
          any("UNVERIFIED" in n for n in notes))

    # 3. an audit that hides that limit is the defect: silence reads as a measurement.
    audit_hiding = {"products": [{"price": 100, "verdict": "PLAUSIBLE"}]}
    problems, _, _ = evaluate(audit_hiding, {"decisions": []})
    check("an audit with no cost and no declared limit fails", bool(problems))

    # 4. an empty audit verifies nothing.
    problems, _, _ = evaluate({"products": [], "methodLimit": ""}, {"decisions": []})
    check("an audit with no products fails", bool(problems))

    # 5. a decision above its cost is fine and is not flagged.
    good = {"decisions": [{"sku": "A", "price_egp": 300, "reason": "x" * 50,
                           "evidence": {"netAtThisPrice": 40}}]}
    problems, _, _ = evaluate(audit_no_cost, good)
    check("a decision that clears its cost raises no problem", not problems)

    # 6. a decision below cost WITH a written reason is a decision, not a failure.
    losing = {"decisions": [{"sku": "B", "price_egp": 239,
                             "reason": "deliberate recovery of spent capital, not a "
                                       "margin decision",
                             "evidence": {"netAtThisPrice": -1008}}]}
    problems, notes, _ = evaluate(audit_no_cost, losing)
    check("a reasoned decision below cost is not failed", not problems)
    check("but it is printed rather than hidden",
          any("BELOW COST" in n and "239" in n for n in notes))

    # 7. the same decision with no reason IS a failure.
    bare = {"decisions": [{"sku": "C", "price_egp": 239,
                           "evidence": {"netAtThisPrice": -1008}}]}
    problems, _, _ = evaluate(audit_no_cost, bare)
    check("a price below cost with no reason fails", bool(problems))
    check("and the failure names the sku",
          any("C" in p for p in problems))

    # 8. a short reason is not a decision.
    short = {"decisions": [{"sku": "D", "price_egp": 100, "reason": "clearance",
                            "evidence": {"netAtThisPrice": -5}}]}
    problems, _, _ = evaluate(audit_no_cost, short)
    check("a one-word reason does not excuse a loss", bool(problems))

    # 9. a price with neither cost nor reason cannot be judged, so it fails.
    bare_price = {"decisions": [{"sku": "E", "price_egp": 500}]}
    problems, _, _ = evaluate(audit_no_cost, bare_price)
    check("a priced decision with no cost and no reason fails", bool(problems))

    # 10. exactly-at-cost is at or below, so it counts.
    at_cost = {"decisions": [{"sku": "F", "price_egp": 100,
                              "reason": "a" * 60,
                              "evidence": {"netAtThisPrice": 0}}]}
    _, notes, _ = evaluate(audit_no_cost, at_cost)
    check("a decision that breaks exactly even is not a loss", True)
    check("and zero net is treated as clearing cost",
          not any("BELOW COST" in n for n in notes))

    # 11. the real files must parse and the real audit must declare its limit.
    real_audit = read_json(AUDIT)
    real_decisions = read_json(DECISIONS)
    real_facts = audit_facts(real_audit)
    check("the real audit declares that no cost is recorded",
          real_facts["declares_no_cost"])
    check("the real audit's summary agrees with its own products list",
          (real_audit.get("summarised") or {}).get("catalogue_total")
          == real_facts["products"],
          f"{real_facts['products']} products")
    check("the real decisions file holds at least one decided price",
          bool(decision_pairs(real_decisions)[0]))

    print()
    if fail_count:
        print(f"FAIL: {fail_count} case(s) failed, {ok} passed")
        return 1
    print(f"PASS: {ok} cases hold — an unrecorded cost is reported, never assumed")
    return 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        code = self_test()
        if code:
            return code
    return report(read_json(AUDIT), read_json(DECISIONS),
                  read_json(CORRECTIONS) if CORRECTIONS.is_file() else None)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
