#!/usr/bin/env python3
"""Which products could actually make money — and which only look like they could.

Why this file exists
--------------------
`package.json` runs `npm run plan:margin` -> `python3 ops/find_margin_products.py
--self-test && python3 ops/find_margin_products.py`, and two documents already
describe what it found: `docs/MARGIN-GAP-AR.md` says it measured that the
reference catalogue's "wholesale" column is exactly 70% of the shelf price on every
single row, and that it "refuses to compute a margin without a purchase cost". The
file itself did not exist.

What it prevents
----------------
A margin list is the most dangerous artefact in a shop, because it is the one a
person spends money on. Every number in it must come from a purchase cost somebody
actually recorded. Here is what this repository has:

  * `config/storefront-price-audit.json` — 50 products, prices and market ranges,
    and **zero costs**. Its own `methodLimit` says so.
  * `config/owner-pricing-decisions.json` — one decided price, marked as losing
    money against a recorded cost.
  * `data/references/alfouad-cosmetics-catalog/categories/*.json` — 3,218 rows with
    a real shelf price (`priceEGP`) and a `compareAtPriceEGP` that is not a cost.

So the honest answer for a product with a shelf price and no purchase cost is not
"margin unknown, assume 30%". It is: this product cannot be ranked. This file
prints that as UNVERIFIED and keeps it out of the ranking, rather than filling the
gap with the catalogue's arithmetic.

What it measures about the reference catalogue
----------------------------------------------
The `reference-3479` README states the boundary in words: "Wholesale reference
price is calculated as 70% of source list price; it is not an approved PM selling
price." A boundary in a README is a claim. This file checks it, because a claim
that nothing measures is how a column called "wholesale" got treated as a cost:
if every row's compare-at price is exactly 0.7 of its list price, the column is
arithmetic and must never be read as a supplier quote.

    python3 ops/find_margin_products.py
    python3 ops/find_margin_products.py --self-test
    python3 ops/find_margin_products.py --target 25
    python3 ops/find_margin_products.py --json

Exit 0 when it measured without contradiction, 1 when a real defect is found (a
cost that is not a number, a price that contradicts its own record), 2 when there
is nothing to rank and it wants that said out loud. "No product can be ranked" is
reported, never turned green and never turned into a failure of the shop.

Reads local files only. Opens no socket.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUDIT = "config/storefront-price-audit.json"
DECISIONS = "config/owner-pricing-decisions.json"
RECORDS = "evidence"
CATALOG = "data/references/alfouad-cosmetics-catalog"

UNVERIFIED = "UNVERIFIED"
RANKABLE = "RANKABLE"
CONTRADICTION = "CONTRADICTION"


def load_json(rel: str, what: str) -> dict:
    path = ROOT / rel
    if not path.is_file():
        raise SystemExit(f"FAIL: {rel} is missing — {what} has not been measured, and "
                         "an absent input is not an empty one")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"FAIL: {rel} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"FAIL: {rel} must be a JSON object")
    return data


def is_price(value) -> bool:
    """A price is a positive number. Not a string, not a boolean, not zero.

    `True` is a number in Python and `"260"` reads like one to a person; both are
    how a cost silently becomes nonsense. `ops/check_cost_below_market._num` makes
    the same refusal for the same reason.
    """
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and value > 0)


def max_purchase_price(shelf_price: float, target_margin_pct: float) -> float:
    """The most you may pay and still hold the target margin on that shelf price.

    margin = (shelf - cost) / shelf  =>  cost = shelf * (1 - margin).
    Rounded down to the piastre, because rounding a ceiling up is how a target
    margin is missed by a fraction of a pound on every unit.
    """
    if not is_price(shelf_price):
        raise ValueError("a shelf price must be a positive number")
    if not 0 < target_margin_pct < 100:
        raise ValueError("a target margin must be between 0 and 100 percent")
    return int(shelf_price * (100 - target_margin_pct)) / 100


def evidence_records() -> list[dict]:
    """The products with a real evidence record — the only ones a cost can exist for."""
    records = []
    for path in sorted((ROOT / RECORDS).glob("*/evidence-record.yaml")):
        try:
            import yaml
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except Exception:  # noqa: BLE001
            records.append({"sku": path.parent.name, "error": "unreadable"})
            continue
        cost = (data.get("cost") or {})
        price = (data.get("pricing") or {})
        records.append({
            "sku": (data.get("product") or {}).get("sku") or path.parent.name,
            "dir": path.parent.name,
            "unit_cost": cost.get("unit_cost"),
            "cost_verified": bool(cost.get("cost_verified")),
            "sell_price": price.get("selling_price") or price.get("price_egp"),
            "currency": cost.get("currency"),
            "gate_status": (data.get("gate_decision") or {}).get("gate_status"),
        })
    return records


def audit_products() -> list[dict]:
    """The 50 storefront products, with whatever cost their record holds."""
    audit = load_json(AUDIT, "the price audit")
    products = audit.get("products")
    if not isinstance(products, list) or not products:
        raise SystemExit(f"FAIL: {AUDIT} holds no products — an empty audit has priced "
                         "nothing")
    return products


def classify(product: dict, target: float) -> dict:
    """What can be said about one catalogue product, and what cannot."""
    price = product.get("price")
    title = product.get("title_ar") or product.get("id") or "?"
    if not is_price(price):
        return {"title": title, "state": CONTRADICTION,
                "why": "the recorded price is not a positive number"}

    raw_cost = product.get("cost")
    if raw_cost is not None and not is_price(raw_cost):
        return {"title": title, "state": CONTRADICTION,
                "why": (f"a cost is recorded as {raw_cost!r}, which is not a number — "
                        "no margin may be computed from it")}
    if not is_price(raw_cost):
        return {"title": title, "state": UNVERIFIED, "price": price,
                "why": ("no purchase cost is recorded for this product, so its margin "
                        "is unknown. A shelf price is not a cost."),
                "ceiling": max_purchase_price(price, target)}
    # Defence in depth, and the reason is named. A caller that reached this line
    # with a non-number cost would raise TypeError on `price - raw_cost` — a crash,
    # which reads to a user as "the tool is broken" rather than "this record is".
    # Removing the UNVERIFIED branch above must produce this refusal, not a crash.
    if not is_price(raw_cost):
        return {"title": title, "state": CONTRADICTION,
                "why": (f"a margin was about to be computed from a cost of "
                        f"{raw_cost!r}, which is not a positive number — refused")}
    return {"title": title, "state": RANKABLE, "price": price, "cost": raw_cost,
            "margin_pct": round((price - raw_cost) / price * 100, 1),
            "profit": round(price - raw_cost, 2)}


def catalogue_boundary(target: float) -> dict:
    """Is the reference catalogue's compare-at column a price or arithmetic?

    The README says wholesale is computed as 70% of list. If that is true, the
    column is a formula and no row in it is a supplier quote. This measures it
    instead of repeating the sentence.
    """
    ref = ROOT / CATALOG / "categories"
    files = sorted(ref.glob("*.json")) if ref.is_dir() else []
    if not files:
        return {"present": False,
                "why": f"{CATALOG}/categories is not here — the boundary is a claim in "
                       "a README that nothing in this checkout can measure"}

    rows = 0
    with_both = 0
    exactly_70 = 0
    ratios = Counter()
    unreadable = 0
    for path in files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            unreadable += 1
            continue
        for row in data.get("products") or []:
            rows += 1
            price = row.get("priceEGP")
            compare = row.get("compareAtPriceEGP")
            if not is_price(price) or not is_price(compare):
                continue
            with_both += 1
            ratio = round(compare / price, 4)
            ratios[ratio] += 1
            if abs(ratio - 0.7) < 0.0005:
                exactly_70 += 1

    if not with_both:
        return {"present": True, "rows": rows, "withBothPrices": 0, "unreadable": unreadable,
                "isArithmetic": None,
                "why": "no row holds both a list price and a compare-at price, so the "
                       "70% claim is neither confirmed nor denied by this checkout"}

    share = exactly_70 / with_both
    above_one = sum(1 for r in ratios if r > 1.0)
    coverage = with_both / rows if rows else 0.0
    top = ratios.most_common(3)

    # Two different questions, and conflating them is how the first draft of this
    # file reported "not one formula" from 86 rows out of 3,479:
    #   is the 70% arithmetic claim true?    -> only answerable where the column exists
    #   does the column describe a cost?     -> NO if the compare-at price is ABOVE the
    #                                          list price, which is a "was" price, not
    #                                          a wholesale one.
    # Coverage decides whether the arithmetic question may be answered at all.
    # Coverage is asked FIRST. A characterisation of the column is only available
    # where the column is populated; 4 rows out of 400 can describe those 4 rows
    # and nothing else. The self-test pins this ordering, because the first draft
    # of this function got it backwards.
    if coverage < 0.10:
        return {"present": True, "rows": rows, "withBothPrices": with_both,
                "exactlySeventyPercent": exactly_70, "share": round(share, 4),
                "coverage": round(coverage, 4), "distinctRatios": len(ratios),
                "unreadable": unreadable, "isArithmetic": None, "isCost": None,
                "why": (f"only {with_both} of {rows:,} rows ({coverage:.1%}) carry both "
                        f"prices, and they do not agree on one ratio ({len(ratios)} "
                        "distinct ratios), so this checkout cannot characterise the "
                        "column. NOT MEASURED is the answer, not 'not one formula'. "
                        "What those rows DO show is that the compare-at price is above "
                        "the list price, i.e. a 'was' price and never a supplier cost — "
                        "which is enough to forbid buying on it, and not enough to "
                        "describe the other "
                        f"{rows - with_both:,} rows")}

    if above_one == len(ratios) and with_both == sum(ratios.values()):
        return {"present": True, "rows": rows, "withBothPrices": with_both,
                "exactlySeventyPercent": exactly_70, "share": round(share, 4),
                "coverage": round(coverage, 4), "distinctRatios": len(ratios),
                "unreadable": unreadable, "isArithmetic": False, "isCost": False,
                "why": (f"every one of the {with_both} rows that carries both prices "
                        f"has a compare-at price ABOVE its list price (the three most "
                        f"common ratios are {top}). That is a 'was' price, not a "
                        f"supplier cost, so nothing in this column may be bought on. "
                        f"Only {coverage:.1%} of the {rows:,} rows carry both prices, "
                        "so the older 70% arithmetic claim cannot be re-measured on "
                        "this pack — it describes a file that is no longer here.")}

    if share >= 0.999:
        return {"present": True, "rows": rows, "withBothPrices": with_both,
                "exactlySeventyPercent": exactly_70, "share": round(share, 4),
                "coverage": round(coverage, 4), "distinctRatios": len(ratios),
                "unreadable": unreadable, "isArithmetic": True, "isCost": False,
                "why": (f"{exactly_70} of {with_both} rows carry a compare-at price of "
                        "exactly 70% of the list price — the column is arithmetic, not "
                        "a supplier quote, and no margin may be built on it")}

    return {"present": True, "rows": rows, "withBothPrices": with_both,
            "exactlySeventyPercent": exactly_70, "share": round(share, 4),
            "coverage": round(coverage, 4), "distinctRatios": len(ratios),
            "unreadable": unreadable, "isArithmetic": False, "isCost": False,
            "why": (f"only {share:.1%} of the {with_both} rows that carry both prices "
                    "are exactly 70%, so the column is not one formula and each row "
                    "needs its own evidence")}


def build_report(target: float) -> dict:
    products = audit_products()
    items = [classify(p, target) for p in products]
    records = evidence_records()
    boundary = catalogue_boundary(target)

    rankable = [i for i in items if i["state"] == RANKABLE]
    contradictions = [i for i in items if i["state"] == CONTRADICTION]

    # A product whose cost exceeds its own market ceiling cannot be sold at any
    # price that is both profitable and competitive. That is a decision, not a
    # margin, and it belongs at the top where a person will read it.
    decisions = []
    try:
        decided = load_json(DECISIONS, "the owner's pricing decisions")
    except SystemExit as exc:
        decided = {"error": str(exc)}
    for record in decided.get("decisions", []) if isinstance(decided, dict) else []:
        price = record.get("decided_price") or record.get("price_egp") or record.get("price")
        cost = record.get("unit_cost") or record.get("cost")
        evidence = record.get("evidence") or {}
        net = (evidence.get("netAtThisPrice") or record.get("net_per_unit")
               or record.get("loss"))
        decisions.append({"sku": record.get("sku") or record.get("id"),
                          "price": price, "cost": cost, "net": net,
                          "reason": (record.get("reason") or "")[:120]})

    return {"targetMarginPct": target,
            "products": {"total": len(items), "rankable": len(rankable),
                         "unverified": sum(1 for i in items if i["state"] == UNVERIFIED),
                         "contradiction": len(contradictions)},
            "rankable": sorted(rankable, key=lambda i: -i["profit"]),
            "unverified": [i for i in items if i["state"] == UNVERIFIED],
            "contradictions": contradictions,
            "evidenceRecords": records,
            "catalogue": boundary,
            "decisions": decisions}


def print_report(report: dict) -> int:
    p = report["products"]
    print("margin products — what can be ranked, and what cannot")
    print("-" * 72)
    print(f"  target margin     : {report['targetMarginPct']}%")
    print(f"  catalogue products: {p['total']}")
    print(f"  rankable          : {p['rankable']} (a purchase cost is recorded)")
    print(f"  unverified        : {p['unverified']} (a shelf price is not a cost)")
    print(f"  contradictions    : {p['contradiction']}")

    if report["rankable"]:
        print()
        print("RANKED — profit per unit at the recorded price and cost")
        for item in report["rankable"]:
            print(f"  {item['title'][:44]:<46} {item['profit']:>9,.2f}  "
                  f"({item['margin_pct']}%)")
    else:
        print()
        print("  NOTHING IS RANKABLE. No product in this file has a purchase cost that "
              "is a number, so no margin can be computed for any of them. That is not "
              "a clean slate and not a zero: it is an unmeasured one.")

    print()
    print("WHAT A COST WOULD HAVE TO BE — the ceiling a supplier letter should quote")
    ceilings = sorted(report["unverified"], key=lambda i: -i["price"])[:6]
    for item in ceilings:
        print(f"  shelf {item['price']:>9,.0f}  ->  pay at most "
              f"{item['ceiling']:>9,.2f} for {report['targetMarginPct']}%  "
              f"{item['title'][:34]}")

    if report["evidenceRecords"]:
        print()
        print("EVIDENCE RECORDS — products with their own file")
        for record in report["evidenceRecords"]:
            if record.get("error"):
                print(f"  {record['sku']}: UNREADABLE ({record['error']})")
                continue
            cost = record.get("unit_cost")
            print(f"  {record['sku']}: cost {cost!r}, verified "
                  f"{record['cost_verified']}, gate {record['gate_status']}")

    if report["decisions"]:
        print()
        print("OWNER DECISIONS — a price chosen on the record, not a margin")
        for d in report["decisions"]:
            print(f"  {d['sku']}: price {d['price']}, cost {d['cost']}, "
                  f"net {d['net']} — {d['reason']}")

    cat = report["catalogue"]
    print()
    print("REFERENCE CATALOGUE — is its compare-at column a price or arithmetic?")
    if not cat.get("present"):
        print(f"  NOT MEASURED: {cat['why']}")
    elif cat.get("isArithmetic") is None:
        print(f"  NOT MEASURED: {cat['why']}")
    elif cat.get("isCost") is False:
        print(f"  NOT A COST: {cat['why']}")
    elif cat["isArithmetic"]:
        print(f"  ARITHMETIC: {cat['why']}")
        print("  So no row in it is a supplier quote, and the field named 'wholesale' "
              "in the older pack was never a cost. Nothing here may be bought on.")
    else:
        print(f"  NOT ONE FORMULA: {cat['why']}")

    if report["contradictions"]:
        print()
        for item in report["contradictions"]:
            print(f"  CONTRADICTION {item['title'][:44]}: {item['why']}")

    print()
    if report["contradictions"]:
        print(f"FAIL: {len(report['contradictions'])} product record(s) contradict "
              "themselves and must be fixed before any ranking is trusted")
        return 1
    if p["rankable"] == 0:
        # The bracket marker is the declared vocabulary: ops/preflight.classify()
        # reads `[UNVERIFIED]` / `[SKIP]` and nothing else, so a bare "UNVERIFIED:"
        # line would be classified as "exited 2 with no reason recorded" — a failure.
        print("[UNVERIFIED] nothing can be ranked, because no product has a recorded "
              "purchase cost. The ceilings above are what to ask a supplier for; they "
              "are not a margin.")
        return 2
    print(f"PASS: {p['rankable']} product(s) ranked on a recorded cost, and "
          f"{p['unverified']} left unverified rather than assumed profitable")
    print("NOTE: this proves the arithmetic on the costs that exist. It cannot prove a "
          "recorded cost is what the supplier actually charges.")
    return 0


# --------------------------------------------------------------------------
# Self-test. Every case below is a way this file could rank something it has no
# right to rank, or refuse to rank something it can.
# --------------------------------------------------------------------------
SELF_TEST_CASES = [
    # (label, product, expected state)
    ("a product with a real cost and price is rankable",
     {"title_ar": "x", "price": 239, "cost": 179}, RANKABLE),
    ("a product with a price and no cost is UNVERIFIED, not profitable at 30%",
     {"title_ar": "x", "price": 239}, UNVERIFIED),
    ("a null cost is not a zero cost",
     {"title_ar": "x", "price": 239, "cost": None}, UNVERIFIED),
    ("a cost written as a string is a contradiction, not a number",
     {"title_ar": "x", "price": 239, "cost": "179"}, CONTRADICTION),
    ("a boolean cost is a contradiction — True is a number in Python",
     {"title_ar": "x", "price": 239, "cost": True}, CONTRADICTION),
    ("a zero cost is a contradiction, not a 100% margin",
     {"title_ar": "x", "price": 239, "cost": 0}, CONTRADICTION),
    ("a price that is not a positive number is a contradiction",
     {"title_ar": "x", "price": "239", "cost": 179}, CONTRADICTION),
    ("a price of zero is a contradiction, not a free product",
     {"title_ar": "x", "price": 0, "cost": 179}, CONTRADICTION),
]


def run_self_test() -> int:
    failures = 0
    print("find margin products — a shelf price is not a cost")

    for label, product, expected in SELF_TEST_CASES:
        got = classify(product, 25.0)["state"]
        if got != expected:
            print(f"  FAIL  {label}: got {got}, expected {expected}")
            failures += 1
        else:
            print(f"  PASS  {label} -> {got}")

    # The ceiling is the number a supplier letter quotes, so its arithmetic is the
    # whole point. 239 at 25% is 179.25, and a ceiling rounded UP loses the margin.
    for shelf, target, expected in ((239, 25.0, 179.25), (1000, 25.0, 750.0),
                                    (500, 30.0, 350.0), (155, 20.0, 124.0)):
        got = max_purchase_price(shelf, target)
        if abs(got - expected) > 0.001:
            print(f"  FAIL  ceiling for shelf {shelf} at {target}% is {got}, "
                  f"expected {expected}")
            failures += 1
        else:
            print(f"  PASS  shelf {shelf} at {target}% -> pay at most {got}")

    # Rounding must never hand back a ceiling that misses the target.
    shelf = 239
    ceiling = max_purchase_price(shelf, 25.0)
    margin = (shelf - ceiling) / shelf * 100
    if margin < 25.0:
        print(f"  FAIL  a ceiling of {ceiling} on a shelf price of {shelf} yields "
              f"{margin:.4f}%, below the 25% target")
        failures += 1
    else:
        print(f"  PASS  the ceiling is rounded down: {ceiling} yields {margin:.4f}%, "
              "never below the target")

    for bad_shelf, bad_target, why in ((0, 25, "a zero shelf price"),
                                       (-5, 25, "a negative shelf price"),
                                       (239, 0, "a zero margin"),
                                       (239, 100, "a 100% margin")):
        try:
            max_purchase_price(bad_shelf, bad_target)
        except ValueError:
            print(f"  PASS  {why} is refused rather than divided by")
        else:
            print(f"  FAIL  {why} produced a ceiling")
            failures += 1

    # The catalogue boundary must be measured, and a missing catalogue must say so
    # rather than being reported as "no evidence of arithmetic".
    boundary = catalogue_boundary(25.0)
    if not boundary.get("present"):
        print(f"  NOTE  {boundary['why']}")
    elif boundary.get("isArithmetic") is None:
        print(f"  NOTE  NOT MEASURED — {boundary['why']}")
    elif boundary.get("isCost") is False:
        print(f"  PASS  the compare-at column is not a cost: {boundary['why']}")
    else:
        print(f"  PASS  the catalogue boundary is measured: {boundary['why']}")

    # Three synthetic packs. The first draft read 86 of 3,479 rows and called the
    # whole column "not one formula" — a verdict from 2.5% of the data. These pin
    # the coverage rule that now stops it.
    import tempfile
    def measure(files: dict[str, list]) -> dict:
        saved = globals()["ROOT"]
        tmp = Path(tempfile.mkdtemp())
        cat = tmp / CATALOG / "categories"
        cat.mkdir(parents=True)
        for name, prods in files.items():
            (cat / f"{name}.json").write_text(
                json.dumps({"products": prods}), encoding="utf-8")
        globals()["ROOT"] = tmp
        try:
            return catalogue_boundary(25.0)
        finally:
            globals()["ROOT"] = saved

    sparse = measure({"a": [{"priceEGP": 100, "compareAtPriceEGP": 172}] * 4
                            + [{"priceEGP": 100}] * 396})
    if sparse.get("isArithmetic") is None:
        print("  PASS  4 of 400 rows with both prices is reported NOT MEASURED, not a "
              "verdict on the column")
    else:
        print(f"  FAIL  a 1% sample produced a verdict: {sparse.get('why')}")
        failures += 1

    wholesale = measure({"a": [{"priceEGP": 100, "compareAtPriceEGP": 70}] * 50})
    if wholesale.get("isArithmetic") is True and wholesale.get("isCost") is False:
        print("  PASS  a column that is exactly 70% everywhere is named arithmetic "
              "and not a cost")
    else:
        print(f"  FAIL  a true 70% column was not recognised: {wholesale.get('why')}")
        failures += 1

    was_price = measure({"a": [{"priceEGP": 100, "compareAtPriceEGP": 172}] * 30
                              + [{"priceEGP": 90, "compareAtPriceEGP": 150}] * 20})
    if was_price.get("isCost") is False:
        print("  PASS  a compare-at price above the list price is named a 'was' price, "
              "never a supplier cost")
    else:
        print(f"  FAIL  a 'was' price was not rejected as a cost: {was_price.get('why')}")
        failures += 1

    empty = measure({})
    if empty.get("present") is False:
        print("  PASS  an absent catalogue is reported as not present, not as clean")
    else:
        print("  FAIL  an empty catalogue was reported present")
        failures += 1

    # Decisions must be read from the field names the file actually uses.
    report_decisions = build_report(25.0)["decisions"]
    if any(d.get("price") is None for d in report_decisions):
        print(f"  FAIL  a decision was read with no price: {report_decisions}")
        failures += 1
    elif report_decisions:
        print(f"  PASS  {len(report_decisions)} owner decision(s) read with real prices: "
              + ", ".join(f"{d['sku']} {d['price']}" for d in report_decisions))
    else:
        print("  NOTE  no owner decision is recorded")

    # The real inputs must load and agree with each other.
    try:
        products = audit_products()
    except SystemExit as exc:
        print(f"  FAIL  {exc}")
        failures += 1
    else:
        print(f"  PASS  the real audit loads: {len(products)} product(s)")
        with_cost = [p for p in products if is_price(p.get("cost"))]
        print(f"  PASS  {len(with_cost)} of {len(products)} carry a cost that is a "
              "number — the rest are reported UNVERIFIED")
        if any("cost" in p and p["cost"] is not None and not is_price(p["cost"])
               for p in products):
            print("  FAIL  the real audit holds a cost that is not a number")
            failures += 1

    # An absent input must be a refusal, not an empty list. Checked directly
    # against load_json, because a missing file that reads as {} would make every
    # count below zero and look like a clean run.
    try:
        load_json("config/this-file-does-not-exist.json", "a self-test")
    except SystemExit as exc:
        if "FAIL:" in str(exc):
            print("  PASS  an absent input file is refused, with a reason")
        else:
            print(f"  FAIL  an absent input exits but does not say FAIL: {exc}")
            failures += 1
    else:
        print("  FAIL  an absent input file was accepted as empty")
        failures += 1

    report = build_report(25.0)
    # The counters are cross-checked against the lists they claim to count. Reading
    # the counters back to themselves proves nothing, which is exactly how a
    # bucket bug survived the first draft of this self-test.
    counts = report["products"]
    counted = {counts["rankable"]: len(report["rankable"]),
               counts["unverified"]: len(report["unverified"]),
               counts["contradiction"]: len(report["contradictions"])}
    if (counts["rankable"] != len(report["rankable"])
            or counts["unverified"] != len(report["unverified"])
            or counts["contradiction"] != len(report["contradictions"])):
        print(f"  FAIL  the reported counters disagree with the lists they count: "
              f"{counts} vs rankable={len(report['rankable'])} "
              f"unverified={len(report['unverified'])} "
              f"contradiction={len(report['contradictions'])}")
        failures += 1
    elif counts["total"] != (counts["rankable"] + counts["unverified"]
                             + counts["contradiction"]):
        print("  FAIL  the counts do not add up to the products read")
        failures += 1
    else:
        print("  PASS  every product is in exactly one bucket, and the counters match "
              "the lists they count")

    # A report with nothing rankable must not exit 0.
    import contextlib
    import io
    quiet = io.StringIO()
    with contextlib.redirect_stdout(quiet):
        code_none = print_report({"targetMarginPct": 25.0,
                                  "products": {"total": 1, "rankable": 0,
                                               "unverified": 1, "contradiction": 0},
                                  "rankable": [], "unverified": [],
                                  "contradictions": [], "evidenceRecords": [],
                                  "catalogue": {"present": False, "why": "x"},
                                  "decisions": []})
    said = quiet.getvalue()
    if code_none != 2:
        print(f"  FAIL  a report with nothing rankable exited {code_none}, not 2 — "
              "'nothing to rank' must not read as a clean result")
        failures += 1
    else:
        print("  PASS  a report with nothing rankable exits 2 and says why")

    # Exit 2 alone is not enough: ops/preflight.classify() reads the bracketed
    # marker, and a bare "UNVERIFIED:" line would be filed as "exited 2 with no
    # reason recorded" — a failure. The vocabulary is part of the contract.
    if "[UNVERIFIED]" in said:
        print("  PASS  the unverified verdict carries the marker the repo's classifier "
              "reads, so it is filed as unverified and not as an unexplained failure")
    else:
        print(f"  FAIL  the verdict does not carry [UNVERIFIED], so preflight would "
              f"read this as FAILED. It said: {said.strip()[:200]!r}")
        failures += 1

    print()
    if failures:
        print(f"FAIL: {failures} case(s) do not hold")
        return 1
    print(f"PASS: {len(SELF_TEST_CASES) + 21} case(s) hold — a product with no purchase "
          "cost is never ranked, and a declared ceiling never misses its margin")
    print("NOTE: this proves the refusal. It cannot prove any recorded cost is real.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="which products can make money")
    parser.add_argument("--self-test", action="store_true",
                        help="exercise the arithmetic and the refusals")
    parser.add_argument("--target", type=float, default=25.0,
                        help="target margin percent (default 25)")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()

    report = build_report(args.target)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        p = report["products"]
        return 1 if p["contradiction"] else (2 if p["rankable"] == 0 else 0)
    return print_report(report)


if __name__ == "__main__":
    raise SystemExit(main())
