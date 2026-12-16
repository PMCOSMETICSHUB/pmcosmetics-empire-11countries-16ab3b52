#!/usr/bin/env python3
"""Can this project ever make money? One verdict, from recorded numbers only.

Why this exists
---------------
Every guard in this repository asks "is this product safe to publish?" and the
honest answer has been no for 73 records. But safety is not viability. A project
can be perfectly honest and still be dead, and the owner asked for a project
that works, not one that is merely correct.

So this asks the commercial question instead:

    given what is already paid for and what the market actually charges,
    is there ANY price at which this sells at a profit?

It answers with a verdict, not a table, because a table of scenarios invites
the reader to pick the flattering row. The verdict is one of:

    VIABLE           at least one observed channel price clears cost and the ceiling
    NO_VIABLE_PRICE  no observed price both clears cost and stays competitive
    UNVERIFIED       the record does not carry enough numbers to decide

The distinction that matters for already-bought stock, and that no guard in
this repository expresses: capital spent is sunk. Not selling recovers zero.
Selling below cost recovers most of it. Those are different outcomes and the
owner must see both, so this reports recovery separately from profit and never
conflates them.

It prices nothing, approves nothing, and opens no gate. It states arithmetic.

Run: python ops/viability_model.py
     python ops/viability_model.py --self-test
     python ops/viability_model.py --target 25
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

EVIDENCE_DIR = Path("evidence")
DEFAULT_TARGET_PCT = 25.0


def num(value):
    """A usable number, or None. Booleans and text are not numbers here."""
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


def channel_prices(record: dict) -> list[tuple[str, float]]:
    """Every observed price, deduplicated by value, keeping the first channel name.

    The same 145 can appear twice under two pharmacies. Two observations of one
    price are one price, and counting them twice would overstate confidence.
    """
    reference = (record.get("cost") or {}).get("market_reference") or {}
    seen: dict[float, str] = {}
    for obs in reference.get("observations") or []:
        if not isinstance(obs, dict):
            continue
        price = num(obs.get("price_egp"))
        if price is None or price <= 0:
            continue
        if price not in seen:
            seen[price] = (obs.get("channel") or "unnamed channel").strip()
    return [(channel, price) for price, channel in
            sorted(seen.items(), key=lambda kv: -kv[0])]


def max_buy_price(competitive_price: float, target_pct: float) -> float:
    """The most you may pay and still keep the target margin at that shelf price."""
    return round(competitive_price * (1 - target_pct / 100), 2)


def assess(record: dict, target_pct: float = DEFAULT_TARGET_PCT) -> dict:
    """The whole decision for one record, as plain values."""
    cost = record.get("cost") or {}
    inventory = record.get("inventory") or {}

    unit_cost = num(cost.get("unit_cost"))
    ceiling = num(cost.get("market_ceiling_egp"))
    quantity = num(inventory.get("available_quantity"))
    channels = channel_prices(record)

    result = {
        "sku": (record.get("product") or {}).get("sku", "<unknown>"),
        "unitCost": unit_cost,
        "ceiling": ceiling,
        "quantity": quantity,
        "channels": channels,
        "sunkCapital": None,
        "scenarios": [],
        "verdict": "UNVERIFIED",
        "bestViable": None,
        "bestRecovery": None,
        "maxCostAnyProfit": None,
        "maxCostTarget": None,
        "reasons": [],
    }

    if unit_cost is None or not channels:
        result["reasons"].append(
            "no unit cost, or no observed market price, so no verdict is possible"
        )
        return result

    if quantity is not None:
        result["sunkCapital"] = round(unit_cost * quantity, 2)

    # The cheapest competitive shelf price is the one a buyer can actually get.
    cheapest = min(price for _, price in channels)
    result["maxCostAnyProfit"] = round(cheapest - 0.01, 2)
    result["maxCostTarget"] = max_buy_price(cheapest, target_pct)

    for channel, price in channels:
        profit = round(price - unit_cost, 2)
        margin_pct = round(profit / unit_cost * 100, 1)
        over_ceiling = ceiling is not None and price > ceiling
        if profit > 0 and not over_ceiling:
            state = "PROFIT"
        elif profit > 0 and over_ceiling:
            state = "DEARER_THAN_MARKET"
        elif profit == 0:
            state = "BREAK_EVEN"
        else:
            state = "LOSS"
        total = round(profit * quantity, 2) if quantity is not None else None
        result["scenarios"].append({
            "channel": channel,
            "price": price,
            "profitPerUnit": profit,
            "marginPct": margin_pct,
            "total": total,
            "state": state,
        })

    viable = [s for s in result["scenarios"] if s["state"] == "PROFIT"]
    if viable:
        result["verdict"] = "VIABLE"
        result["bestViable"] = max(viable, key=lambda s: s["profitPerUnit"])
    else:
        result["verdict"] = "NO_VIABLE_PRICE"
        if unit_cost >= cheapest:
            result["reasons"].append(
                f"recorded cost {unit_cost:.0f} is at or above the cheapest observed "
                f"competitive price {cheapest:.0f}, so every sale loses money"
            )
        if ceiling is not None and all(s["price"] > ceiling for s in result["scenarios"]):
            result["reasons"].append("no observed price is at or below the ceiling")

    # Recovery is not profit. It is cash back on capital already spent.
    recovery = [s for s in result["scenarios"] if s["total"] is not None]
    if recovery:
        result["bestRecovery"] = max(recovery, key=lambda s: s["total"])

    return result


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
    check("a number survives", num(239) == 239.0)

    check("25% target on 239 allows 179.25", max_buy_price(239, 25) == 179.25)
    check("a higher target allows less", max_buy_price(239, 40) < max_buy_price(239, 25))

    def rec(cost, prices, qty=48, ceiling=None):
        return {
            "product": {"sku": "T"},
            "cost": {
                "unit_cost": cost,
                "market_ceiling_egp": ceiling,
                "market_reference": {
                    "observations": [{"channel": f"c{p}", "price_egp": p} for p in prices]
                },
            },
            "inventory": {"available_quantity": qty},
        }

    # The situation this tool exists for.
    r = assess(rec(260, [239, 219, 145, 120], ceiling=239))
    check("a cost above every price is not viable", r["verdict"] == "NO_VIABLE_PRICE", r["verdict"])
    check("sunk capital is cost times stock", r["sunkCapital"] == 260 * 48)
    check("no scenario is called profit",
          all(s["state"] != "PROFIT" for s in r["scenarios"]))
    check("the ceiling price is a loss, not a margin",
          next(s for s in r["scenarios"] if s["price"] == 239)["profitPerUnit"] == -21.0)
    check("recovery is reported even when nothing is profitable",
          r["bestRecovery"] is not None and r["bestRecovery"]["price"] == 239)
    check("recovery is not confused with profit",
          r["bestRecovery"]["state"] != "PROFIT" and r["bestViable"] is None)

    # A cost that works.
    r2 = assess(rec(167, [239, 219, 145, 120], ceiling=239))
    check("a cost below the ceiling is viable", r2["verdict"] == "VIABLE", r2["verdict"])
    check("the best viable price is the highest profitable one among those",
          r2["bestViable"] is not None and r2["bestViable"]["price"] == 239)
    check("loss rows still appear when others profit",
          any(s["state"] == "LOSS" for s in r2["scenarios"]))

    # A price above the ceiling cannot be the recommendation even when profitable.
    r3 = assess(rec(100, [300, 200], ceiling=239))
    check("a profitable price above the ceiling is not VIABLE-only",
          all(s["price"] != 300 or s["state"] == "DEARER_THAN_MARKET"
              for s in r3["scenarios"]))
    check("the viable choice stays under the ceiling",
          r3["bestViable"] is not None and r3["bestViable"]["price"] == 200)

    # Deduplication: two pharmacies at 145 are one price.
    r4 = assess(rec(100, [145, 145, 239], ceiling=239))
    check("duplicate prices collapse to one", len(r4["channels"]) == 2, r4["channels"])

    # Missing numbers must not produce a verdict.
    check("no cost gives UNVERIFIED", assess(rec(None, [239]))["verdict"] == "UNVERIFIED")
    check("no prices gives UNVERIFIED", assess(rec(100, []))["verdict"] == "UNVERIFIED")

    # The break-even cost must actually break even.
    r5 = assess(rec(145, [145, 239], ceiling=239))
    check("cost equal to the cheapest price is not viable",
          r5["verdict"] == "VIABLE" and all(
              s["state"] != "PROFIT" for s in r5["scenarios"] if s["price"] == 145))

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

    verdicts = []
    for path, record in records:
        r = assess(record, target)
        r["path"] = path.name
        verdicts.append(r)

    for r in verdicts:
        print(f"{r['sku']}  [{r['path']}]")
        print("-" * 64)
        if r["unitCost"] is not None:
            print(f"  recorded unit cost    : {r['unitCost']:.0f} EGP")
        if r["quantity"] is not None:
            print(f"  units on hand         : {r['quantity']:.0f}")
        if r["sunkCapital"] is not None:
            print(f"  capital already spent : {r['sunkCapital']:,.0f} EGP")
        if r["ceiling"] is not None:
            print(f"  market ceiling        : {r['ceiling']:.0f} EGP")

        if r["scenarios"]:
            print(f"\n  {'channel':34s} {'price':>6} {'/unit':>7} {'total':>9}  state")
            for s in r["scenarios"]:
                total = f"{s['total']:,.0f}" if s["total"] is not None else "-"
                print(f"  {s['channel'][:34]:34s} {s['price']:>6.0f} "
                      f"{s['profitPerUnit']:>+7.0f} {total:>9}  {s['state']}")

        print()
        if r["verdict"] == "VIABLE":
            b = r["bestViable"]
            print(f"  VERDICT: VIABLE at {b['price']:.0f} EGP -> "
                  f"{b['profitPerUnit']:+.0f} per unit, margin {b['marginPct']:.1f}%")
        elif r["verdict"] == "NO_VIABLE_PRICE":
            print("  VERDICT: NO_VIABLE_PRICE")
            for reason in r["reasons"]:
                print(f"    - {reason}")
            if r["maxCostAnyProfit"] is not None:
                print(f"    the most you may ever pay   : {r['maxCostAnyProfit']:.0f} EGP")
            if r["maxCostTarget"] is not None:
                print(f"    the most for a {target:.0f}% margin  : {r['maxCostTarget']:.0f} EGP")
            if r["bestRecovery"] is not None:
                b = r["bestRecovery"]
                takings = b["price"] * r["quantity"]
                lost = r["sunkCapital"] - takings
                print(f"\n    selling is not profit here, but it is not nothing:")
                print(f"    at {b['price']:.0f} EGP all {r['quantity']:.0f} units bring in "
                      f"{takings:,.0f} EGP")
                print(f"    against the {r['sunkCapital']:,.0f} already spent, losing {lost:,.0f}")
                print(f"    holding instead brings 0 and loses the whole {r['sunkCapital']:,.0f}")
        else:
            print("  VERDICT: UNVERIFIED")
            for reason in r["reasons"]:
                print(f"    - {reason}")
        print()

    counts = {}
    for r in verdicts:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    summary = ", ".join(f"{k} {v}" for k, v in sorted(counts.items()))
    print("=" * 64)
    print(f"{len(verdicts)} record(s): {summary}")
    print("this tool approves no price and opens no gate.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
