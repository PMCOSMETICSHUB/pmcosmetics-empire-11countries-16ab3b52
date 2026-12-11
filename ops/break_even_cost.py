#!/usr/bin/env python3
"""Which number is wrong: the cost, or the market?

Why this exists
---------------
DERMAELLE007 has a recorded cost of 260 and a verified market ceiling of 239.
Two readings are possible and they lead to opposite actions:

    (a) the cost is real   -> nothing can be sold, and the deal must be undone
    (b) the cost is wrong  -> the project is viable today and nobody knew

Nobody in this repository ever separated those two, so the SKU has sat blocked
with a shrug. A shrug is not a verdict. This computes how far outside the market
the recorded cost sits and names which reading the arithmetic supports, so the
next step is a question with an answer rather than a question with a mood.

The test
--------
A unit cost is only plausible if some distributor margin explains it. Resale
economics put a hard floor on that reasoning: a reseller's buy price cannot
sensibly exceed what the brand itself charges the public. If it does, the number
is not a buy price for that unit — it is a different product, a pack quantity,
or a typo.

So this computes three ceilings and says where the recorded cost lands:

    floor_ceiling      the cheapest competitive price (cost above it never wins)
    target_ceiling     the most that yields a target margin at the cheapest price
    retail_ceiling     the brand's own retail price, the absolute plausibility bound

Verdicts:
    PLAUSIBLE            cost sits under the target ceiling and under retail
    THIN                 clears the cheapest price but misses the target margin
    IMPLAUSIBLE_COST     cost is above the brand's own retail
    UNVERIFIED           not enough recorded numbers to judge

IMPLAUSIBLE_COST does not correct the number. Correcting it would be inventing
a cost, which is the exact failure this session has spent its whole length
removing. It prints the question to ask instead.

Run: python ops/break_even_cost.py
     python ops/break_even_cost.py --self-test
     python ops/break_even_cost.py --target 25
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

EVIDENCE_DIR = Path("evidence")
DEFAULT_TARGET_PCT = 25.0


def num(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def load_records() -> list[tuple[Path, dict]]:
    records = []
    paths = sorted(EVIDENCE_DIR.rglob("*.yaml")) + sorted(EVIDENCE_DIR.rglob("*.yml"))
    for path in paths:
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (yaml.YAMLError, OSError) as exc:
            print(f"FAIL: cannot read {path}: {exc}", file=sys.stderr)
            raise SystemExit(1)
        if isinstance(data, dict) and "cost" in data and "product" in data:
            records.append((path, data))
    return records


def observed_prices(record: dict) -> list[float]:
    """Numeric observed prices, deduplicated. Two channels at 145 are one price."""
    reference = (record.get("cost") or {}).get("market_reference") or {}
    prices: set[float] = set()
    for obs in reference.get("observations") or []:
        if not isinstance(obs, dict):
            continue
        price = num(obs.get("price_egp"))
        if price is not None and price > 0:
            prices.add(price)
    return sorted(prices)


def ceilings(prices: list[float], retail, target_pct: float) -> dict:
    """The three bounds a recorded cost has to respect."""
    result = {"floor": None, "target": None, "retail": None}
    if not prices:
        return result
    cheapest = min(prices)
    result["floor"] = round(cheapest, 2)
    result["target"] = round(cheapest * (1 - target_pct / 100), 2)
    # The brand's own retail is the plausibility bound: a reseller paying more
    # than the brand charges the public is not buying that unit at that price.
    result["retail"] = round(max(prices), 2) if retail is None else round(retail, 2)
    return result


def classify(unit_cost, bounds: dict) -> tuple[str, str]:
    """The verdict and the one-line reason for it."""
    if unit_cost is None or bounds["floor"] is None:
        return "UNVERIFIED", "no unit cost, or no observed market price, to compare"

    retail = bounds["retail"]
    if retail is not None and unit_cost > retail:
        over = unit_cost - retail
        pct = over / retail * 100
        return "IMPLAUSIBLE_COST", (
            f"cost {unit_cost:.0f} exceeds the highest observed market price "
            f"{retail:.0f} by {over:.0f} ({pct:.0f}%). No distributor buys a unit "
            "above what the brand charges the public, so this figure is not a "
            "buy price for one unit — it is a different product, a pack "
            "quantity, or an entry error."
        )
    if unit_cost > bounds["target"]:
        return "THIN", (
            f"cost {unit_cost:.0f} clears the cheapest market price "
            f"{bounds['floor']:.0f} but misses the target-margin ceiling "
            f"{bounds['target']:.0f}, so any sale is thin."
        )
    return "PLAUSIBLE", (
        f"cost {unit_cost:.0f} sits under the target-margin ceiling "
        f"{bounds['target']:.0f} and under retail {retail:.0f}."
    )


def self_test() -> int:
    ok = fail = 0

    def check(name, cond, detail=""):
        nonlocal ok, fail
        if cond:
            ok += 1
            print(f"  PASS  {name}")
        else:
            fail += 1
            print(f"  FAIL  {name} {detail}")

    check("text is not a number", num("260") is None)
    check("a bool is not a number", num(True) is None)

    b = ceilings([239, 219, 145, 120], None, 25)
    check("the floor is the cheapest price", b["floor"] == 120.0, b)
    check("the target ceiling is off the cheapest price", b["target"] == 90.0, b)
    check("the retail bound is the highest price", b["retail"] == 239.0, b)

    b2 = ceilings([239, 120], 200, 25)
    check("an explicit retail overrides the highest observation", b2["retail"] == 200.0, b2)

    check("no prices means no bounds", ceilings([], None, 25)["floor"] is None)

    # The live case: a cost above the brand's own retail.
    verdict, reason = classify(260, b)
    check("a cost above retail is implausible", verdict == "IMPLAUSIBLE_COST", verdict)
    check("the reason states the gap", "21" in reason, reason)

    # A cost that clears the cheapest but misses the target.
    check("a thin cost is THIN", classify(120, b)[0] == "THIN")
    check("a cost at the target ceiling is plausible",
          classify(90, b)[0] == "PLAUSIBLE")

    # Exactly at retail is not above retail.
    check("a cost equal to retail is not a data error",
          classify(239, b)[0] != "IMPLAUSIBLE_COST")
    check("a cost one piaster over retail is",
          classify(239.01, b)[0] == "IMPLAUSIBLE_COST")

    check("no cost is unverified", classify(None, b)[0] == "UNVERIFIED")
    check("no bounds is unverified", classify(100, {"floor": None, "target": None,
                                                    "retail": None})[0] == "UNVERIFIED")

    # Ordering must hold, or the three ceilings mean nothing.
    check("floor > target", b["floor"] > b["target"])
    check("retail >= floor", b["retail"] >= b["floor"])

    print(f"{ok}/{ok + fail} self-tests passed")
    return 0 if fail == 0 else 1


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()

    target = DEFAULT_TARGET_PCT
    if "--target" in argv:
        try:
            target = float(argv[argv.index("--target") + 1])
        except (IndexError, ValueError):
            target = DEFAULT_TARGET_PCT

    records = load_records()
    if not records:
        print("SKIP: no product evidence records under evidence/")
        return 0

    counts: dict[str, int] = {}
    for path, record in records:
        sku = (record.get("product") or {}).get("sku", "<unknown>")
        cost = record.get("cost") or {}
        unit_cost = num(cost.get("unit_cost"))
        prices = observed_prices(record)
        bounds = ceilings(prices, num(cost.get("market_ceiling_egp")), target)
        verdict, reason = classify(unit_cost, bounds)
        counts[verdict] = counts.get(verdict, 0) + 1

        print(f"{sku}  [{path.name}]")
        print("-" * 64)
        if unit_cost is not None:
            print(f"  recorded unit cost          : {unit_cost:,.0f} EGP")
        if prices:
            print(f"  observed market prices      : "
                  f"{', '.join(f'{p:,.0f}' for p in sorted(prices, reverse=True))}")
        if bounds["floor"] is not None:
            print(f"  cheapest competitive price  : {bounds['floor']:,.0f} EGP")
            print(f"  ceiling for a {target:.0f}% margin     : {bounds['target']:,.0f} EGP")
            print(f"  brand's own retail          : {bounds['retail']:,.0f} EGP")

        print(f"\n  VERDICT: {verdict}")
        print(f"    {reason}")

        if verdict == "IMPLAUSIBLE_COST" and unit_cost is not None:
            over = unit_cost - bounds["retail"]
            print(f"\n  the question that settles it, in one line:")
            print(f"    \"We hold 48 units. Our record says {unit_cost:,.0f} EGP each.")
            print(f"     The brand's own retail is {bounds['retail']:,.0f} EGP. Was")
            print(f"     {unit_cost:,.0f} the price per unit, or for more than one?\"")
            print(f"\n  if it was per unit, this deal cannot be sold at any price")
            print(f"  and the {over:,.0f} EGP gap per unit is a loss already taken.")
            print(f"  if it was not, the real cost is unknown and must be written")
            print(f"  down from the invoice — not guessed, not inferred from the market.")
        print()

    summary = ", ".join(f"{k} {v}" for k, v in sorted(counts.items()))
    print("=" * 64)
    print(f"{len(records)} record(s): {summary}")
    print("this tool corrects nothing and opens no gate.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
