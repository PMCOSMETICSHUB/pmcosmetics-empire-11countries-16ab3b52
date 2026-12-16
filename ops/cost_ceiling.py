#!/usr/bin/env python3
"""What is the most I may pay for one unit and still make a target margin?

Why this exists
---------------
The catalogue has 16 live prices and zero recorded purchase costs. Every list
of marketplaces hit the same wall: you cannot say whether a price is good
without knowing what the unit cost, because "plausible" is not "profitable".

The repository's rule is that a cost is never invented. ops/break_even_cost.py
already enforces it — IMPLAUSIBLE_COST prints the question instead of writing
a number. This script keeps that rule and answers the useful half of it.

It does not guess what you paid. It computes the ceiling: given the price that
is live on the storefront right now, and the fees that come off the top, what
is the highest unit cost at which the sale still clears the target margin.

That number is not a guess and not an invention. It is arithmetic on a price
already published. You then compare it to the supplier's invoice, which is a
fact only you hold.

The base
--------
It also reports what wholesale would *have to* look like against the observed
retail floor. If a product retails in Egypt from 850 EGP and you need 25% at
that price, the buy price has to be at or under that ceiling. Where the two
ceiling numbers disagree sharply, the live price is the wrong lever and the
cost is the right one.

Costs that come off the top, per sale:
    --fees-pct     payment/settlement fee, default 3%
    --shipping     delivery you absorb, default 0
    --packaging    box/insert you add, default 0
Nothing is assumed beyond the fee; the others default to zero and are named so
that leaving them at zero is a visible choice rather than a hidden one.

Verdicts per product:
    ROOM        the ceiling is high enough that a normal wholesale price fits
    TIGHT       the ceiling is below a plausible wholesale price at that retail
    IMPOSSIBLE  fees and margin eat the whole price; no cost works
    UNPRICED    no live price or no observed retail range to judge against

Run: python ops/cost_ceiling.py
     python ops/cost_ceiling.py --self-test
     python ops/cost_ceiling.py --target 25 --fees-pct 3
     python ops/cost_ceiling.py --json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

AUDIT = Path("config/storefront-price-audit.json")
APPLIED = Path("config/applied-price-corrections.json")
EVIDENCE_ROWS = [Path("evidence/DERMAELLE007/evidence-record.yaml")]

DEFAULT_TARGET_PCT = 25.0
DEFAULT_FEES_PCT = 3.0

# A wholesale price is normally below the retail floor; how far below is a band,
# not a number. These are used ONLY to label whether the ceiling leaves room,
# never as a recorded cost. Cosmetic distribution in Egypt commonly lands
# between 30% and 50% off the retail shelf price, so the band is the two ends.
WHOLESALE_BAND = (0.50, 0.70)  # buy price as a fraction of the retail floor


def money(v):
    return f"{v:,.0f}"


def ceiling(price, target_pct=DEFAULT_TARGET_PCT, fees_pct=DEFAULT_FEES_PCT,
            shipping=0.0, packaging=0.0):
    """Highest unit cost at which the sale keeps `target_pct` of the price.

    Margin is taken on the selling price (the usual reading in retail), after
    the per-sale costs have come off the top.
    """
    if price is None or price <= 0:
        return None
    net = price * (1.0 - fees_pct / 100.0) - shipping - packaging
    if net <= 0:
        return 0.0
    return max(0.0, net * (1.0 - target_pct / 100.0))


def judge(ceil, retail_floor):
    """Does the ceiling leave room for a wholesale price at that retail?"""
    if ceil is None:
        return "UNPRICED"
    if ceil <= 0:
        return "IMPOSSIBLE"
    if not retail_floor or retail_floor <= 0:
        return "UNPRICED"
    cheap_wholesale = retail_floor * WHOLESALE_BAND[0]   # 50% off retail
    dear_wholesale = retail_floor * WHOLESALE_BAND[1]    # 30% off retail
    if ceil >= dear_wholesale:
        return "ROOM"
    if ceil >= cheap_wholesale:
        return "TIGHT"
    return "IMPOSSIBLE"


def load_recorded_costs():
    """Any unit cost actually recorded in an evidence record, never estimated.

    Only a `cost.unit_cost` that a record already carries is returned. The
    record's own `cost_verified` flag is carried through so an unverified cost
    can never be printed as if it were a fact.
    """
    import yaml
    costs = {}
    for path in EVIDENCE_ROWS:
        if not path.exists():
            continue
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        c = doc.get("cost") or {}
        # the sku lives under `product`, not at the document top level
        sku = (doc.get("product") or {}).get("sku") or doc.get("sku")
        uc = c.get("unit_cost")
        if sku and isinstance(uc, (int, float)) and not isinstance(uc, bool):
            costs[sku] = {"unit_cost": float(uc),
                          "verified": bool(c.get("cost_verified"))}
    return costs


def load():
    audit = json.loads(AUDIT.read_text(encoding="utf-8"))
    applied = json.loads(APPLIED.read_text(encoding="utf-8"))
    rows = {p["id"]: p for p in audit["products"]}
    live = {a["id"]: a["now"] for a in applied["prices"]}
    # DERMAELLE007 is live too and is not in the corrections file
    live.setdefault("cmurgajp8000206lelenjxnzp", 239.0)
    # the only product with an evidence record, so the only one with a recorded cost
    SKU_BY_ID = {"cmurgajp8000206lelenjxnzp": "DERMAELLE007"}
    out = []
    for pid, price in live.items():
        src = rows.get(pid, {})
        out.append({
            "id": pid,
            "title_ar": src.get("title_ar", ""),
            "price": float(price),
            "retail_low": src.get("low"),
            "retail_high": src.get("high"),
            "sku": SKU_BY_ID.get(pid),
        })
    return out


def main(argv):
    target = DEFAULT_TARGET_PCT
    fees = DEFAULT_FEES_PCT
    shipping = packaging = 0.0
    as_json = "--json" in argv
    for i, a in enumerate(argv):
        if a == "--target" and i + 1 < len(argv):
            target = float(argv[i + 1])
        if a == "--fees-pct" and i + 1 < len(argv):
            fees = float(argv[i + 1])
        if a == "--shipping" and i + 1 < len(argv):
            shipping = float(argv[i + 1])
        if a == "--packaging" and i + 1 < len(argv):
            packaging = float(argv[i + 1])

    if "--self-test" in argv:
        return self_test()

    rows = load()
    results = []
    for r in rows:
        c = ceiling(r["price"], target, fees, shipping, packaging)
        results.append({**r, "max_cost": c, "verdict": judge(c, r["retail_low"])})

    if as_json:
        print(json.dumps({"targetPct": target, "feesPct": fees,
                          "shipping": shipping, "packaging": packaging,
                          "products": results}, ensure_ascii=False, indent=2))
        return 0

    print(f"Cost ceiling at {target:.0f}% margin, {fees:.0f}% fees"
          + (f", {money(shipping)} shipping" if shipping else "")
          + (f", {money(packaging)} packaging" if packaging else ""))
    print()
    print(f"{'product':44} {'live':>7} {'max cost':>9} {'floor':>7}  verdict")
    print("-" * 84)
    order = {"IMPOSSIBLE": 0, "TIGHT": 1, "ROOM": 2, "UNPRICED": 3}
    for r in sorted(results, key=lambda x: (order[x["verdict"]], -(x["max_cost"] or 0))):
        title = (r["title_ar"] or r["id"])[:44]
        floor = money(r["retail_low"]) if r["retail_low"] else "-"
        print(f"{title:44} {money(r['price']):>7} {money(r['max_cost'] or 0):>9} {floor:>7}  {r['verdict']}")

    counts = {}
    for r in results:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    print()
    print("  " + " · ".join(f"{counts.get(k,0)} {k}" for k in
                            ("ROOM", "TIGHT", "IMPOSSIBLE", "UNPRICED")))

    # Where a cost is actually recorded in an evidence record, say whether the
    # ceiling clears it. The recorded cost is never adjusted to match.
    recorded = load_recorded_costs()
    hits = [r for r in results if r["sku"] in recorded]
    if hits:
        print()
        print("Recorded costs, compared to the ceiling")
        for r in hits:
            rec = recorded[r["sku"]]
            gap = r["max_cost"] - rec["unit_cost"]
            tag = "VERIFIED" if rec["verified"] else "UNVERIFIED COST"
            print(f"  {r['sku']:<14} live {money(r['price'])}  "
                  f"cost {money(rec['unit_cost'])} ({tag})  "
                  f"ceiling {money(r['max_cost'])}  "
                  f"{'+' if gap >= 0 else ''}{money(gap)}")
            if gap < 0:
                print(f"  {'':<14} cost is {money(-gap)} above the ceiling: "
                      "no price both competes and profits")
    print()
    print("A max cost is the most you may pay, not what you did pay.")
    print("Compare it to the supplier invoice; only you hold that number.")
    return 0


def self_test():
    fails = []

    def check(name, got, want):
        if got != want:
            fails.append(f"{name}: got {got!r}, wanted {want!r}")

    # a simple case, worked by hand: 1000 price, 0 fees, 0 extras, 25% -> 750
    check("plain 25% of 1000", ceiling(1000, 25, 0, 0, 0), 750.0)
    # fees come off the top before margin is taken: 1000 - 3% = 970, *0.75 = 727.5
    check("fees before margin", ceiling(1000, 25, 3, 0, 0), 727.5)
    # shipping reduces the base: 1000 - 50 = 950, *0.75 = 712.5
    check("shipping reduces the base", ceiling(1000, 25, 0, 50, 0), 712.5)
    # a zero price has no ceiling rather than a crash
    check("zero price", ceiling(0), None)
    # fees above the whole price means nothing is left, never a negative cost
    check("fees eat everything", ceiling(100, 25, 120, 0, 0), 0.0)

    # ordering: a higher target margin can only lower the ceiling
    check("higher margin lowers ceiling",
          ceiling(1000, 40, 0, 0, 0) < ceiling(1000, 25, 0, 0, 0), True)

    # the verdict must not claim room where the ceiling is under a cheap wholesale
    # band: buy price is taken as 50-70% of the retail floor, so at a 1000 floor
    # a ceiling of 700+ leaves room, 500-699 is tight, under 500 is impossible.
    check("no room when ceiling is tiny", judge(10, 1000), "IMPOSSIBLE")
    check("room at a good ceiling", judge(750, 1000), "ROOM")
    check("tight in the band", judge(600, 1000), "TIGHT")
    check("the band edge counts as room", judge(700, 1000), "ROOM")
    check("unpriced without a retail floor", judge(500, None), "UNPRICED")

    # the real catalogue must load and every live product must get a verdict
    rows = load()
    check("live products load", len(rows) >= 16, True)
    for r in rows:
        if r["price"] <= 0:
            fails.append(f"{r['id']} has a non-positive live price")
        if judge(ceiling(r["price"]), r["retail_low"]) not in (
                "ROOM", "TIGHT", "IMPOSSIBLE", "UNPRICED"):
            fails.append(f"{r['id']} got no verdict")

    # the one recorded cost in the repo must still be read, still be flagged
    # unverified, and still land above its ceiling. If any of that changes the
    # number moved and the conclusion must be re-derived, not assumed.
    rec = load_recorded_costs()
    check("the recorded cost is read", "DERMAELLE007" in rec, True)
    if "DERMAELLE007" in rec:
        d = rec["DERMAELLE007"]
        check("the recorded cost is 260", d["unit_cost"], 260.0)
        check("the recorded cost is not verified", d["verified"], False)
        derma = [r for r in rows if r["sku"] == "DERMAELLE007"]
        check("DERMAELLE007 is live", len(derma), 1)
        if derma:
            c = ceiling(derma[0]["price"])
            check("its cost sits above its ceiling", d["unit_cost"] > c, True)

    if fails:
        print("FAIL")
        for f in fails:
            print("  " + f)
        return 1
    print(f"self-test: {len(rows)} live products judged, arithmetic checked by hand")
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
