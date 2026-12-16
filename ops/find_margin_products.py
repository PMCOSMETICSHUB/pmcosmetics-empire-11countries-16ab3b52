#!/usr/bin/env python3
"""What the reference catalog can honestly tell you about margin — and what it cannot.

A first version of this tool ranked 1,739 products by margin and printed a
confident top 20. Every one of them showed exactly 30.0%. That uniformity was
the tell: real supplier prices vary, so a constant ratio means the number was
manufactured, not observed.

Measured across all 3,218 rows of data/catalog/reference-3479:

    wholesale == public * 0.7   3218 / 3218  (100.00%)
    discount  == public * 0.3   3218 / 3218  (100.00%)
    distinct wholesale/public ratios          3   (0.7, and two rounding flakes)

So the catalog's "wholesale after 30% discount" column is not a supplier quote.
It is the public price multiplied by 0.7. Ranking products on it recommends
stock on a price nobody ever offered — the same defect as a guard that reports
green on nothing, which is the thing this whole session has been removing.

What the catalog DOES hold, truly: the public shelf price, an image URL and a
product URL, per product. That is enough to set a maximum acceptable buy price,
which is exactly what a supplier letter needs.

So this tool computes, from the shelf price only:

    maxBuy(target margin) = shelf * (1 - target)

and refuses to state a margin it has not been given a real buy price for.

Run: python ops/find_margin_products.py
     python ops/find_margin_products.py --self-test
     python ops/find_margin_products.py --top 15 --target 25
"""
from __future__ import annotations

import csv
import glob
import os
import sys

PARTS = sorted(glob.glob("data/catalog/reference-3479/unique-products-part-*.csv"))

COL_NAME = "اسم المنتج"
COL_BRAND = "العلامة التجارية"
COL_CAT = "التصنيف الأساسي المرجعي"
COL_PUBLIC = "سعر الجمهور المرجعي (ج.م)"
COL_WHOLESALE = "سعر الجملة المرجعي بعد الخصم (ج.م)"
COL_AVAIL = "التوفر لدى المصدر المرجعي فقط"
COL_URL = "رابط المنتج المرجعي"
COL_RIGHTS = "حقوق استخدام الصورة"
COL_SCOPE = "مراجعة النطاق"

DERIVED_RATIO = 0.7  # what the catalog's wholesale column actually equals


def money(value: str):
    """A price, or None. Zero is not a usable price."""
    if value is None:
        return None
    text = value.strip().replace(",", "")
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    return number if number > 0 else None


def max_buy(shelf: float, target_pct: float) -> float:
    """The most you may pay per unit and still keep the target margin."""
    return round(shelf * (1 - target_pct / 100), 2)


def is_derived(public: float, wholesale: float) -> bool:
    """Is this wholesale figure just the public price times 0.7?

    A tolerance of one piaster absorbs the rounding in the source file without
    ever excusing a genuinely different quote.
    """
    return abs(wholesale - public * DERIVED_RATIO) < 0.01


def load(paths: list[str]) -> tuple[list[dict], dict]:
    """Shelf-price facts per product, plus how honest the wholesale column is."""
    rows: list[dict] = []
    seen: set[str] = set()
    stats = {"read": 0, "derived": 0, "quoted": 0, "unavailable": 0, "outOfScope": 0}

    for path in paths:
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
            for raw in csv.DictReader(fh):
                name = (raw.get(COL_NAME) or "").strip()
                public = money(raw.get(COL_PUBLIC))
                if not name or public is None:
                    continue
                key = (raw.get("Handle المرجعي") or name).strip()
                if key in seen:
                    continue
                seen.add(key)
                stats["read"] += 1

                wholesale = money(raw.get(COL_WHOLESALE))
                if wholesale is not None:
                    if is_derived(public, wholesale):
                        stats["derived"] += 1
                    else:
                        stats["quoted"] += 1

                if "غير متاح" in (raw.get(COL_AVAIL) or ""):
                    stats["unavailable"] += 1
                    continue
                scope = (raw.get(COL_SCOPE) or "").strip()
                if scope and "خارج" in scope:
                    stats["outOfScope"] += 1
                    continue

                rows.append({
                    "name": name,
                    "brand": (raw.get(COL_BRAND) or "").strip(),
                    "category": (raw.get(COL_CAT) or "").strip(),
                    "shelf": public,
                    "url": (raw.get(COL_URL) or "").strip(),
                    "rights": (raw.get(COL_RIGHTS) or "").strip(),
                })
    return rows, stats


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

    check("empty is not a price", money("") is None)
    check("zero is not a usable price", money("0") is None)
    check("a real price parses", money("1,5500") == 15500.0)
    check("text is not a price", money("غير متاح") is None)

    # The defect this tool exists to expose.
    check("public*0.7 is recognised as derived", is_derived(1000.0, 700.0))
    check("rounding does not make it look quoted", is_derived(1000.0, 700.004))
    check("a real different quote is not derived", not is_derived(1000.0, 640.0))
    check("a higher buy price is not derived", not is_derived(239.0, 260.0))

    # The ceiling maths, which is what a letter needs.
    check("25% target on a 100 shelf allows 75", max_buy(100.0, 25) == 75.0)
    check("a higher target allows less", max_buy(100.0, 40) < max_buy(100.0, 25))
    check("a 0% target allows the full shelf price", max_buy(100.0, 0) == 100.0)
    check("the ceiling never reaches the shelf at a real target",
          max_buy(239.0, 20) < 239.0)

    # DERMAELLE007's actual numbers must be judged not derived and be refused.
    check("260 against 239 is a quoted (and impossible) price",
          not is_derived(239.0, 260.0))

    print(f"{ok}/{ok + fail} self-tests passed")
    return 0 if fail == 0 else 1


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()

    top = 12
    target = 25.0
    if "--top" in argv:
        try:
            top = int(argv[argv.index("--top") + 1])
        except (IndexError, ValueError):
            top = 12
    if "--target" in argv:
        try:
            target = float(argv[argv.index("--target") + 1])
        except (IndexError, ValueError):
            target = 25.0

    if not PARTS:
        print("UNVERIFIED: no reference-3479 part files are readable here")
        return 2

    rows, stats = load(PARTS)
    if not rows:
        print("the reference catalog yielded no usable shelf prices")
        return 1

    print("what the catalog's price columns actually are")
    print("-" * 60)
    print(f"  products read            : {stats['read']}")
    print(f"  wholesale = public*0.7   : {stats['derived']}  <- derived, not quoted")
    print(f"  wholesale that is a quote: {stats['quoted']}")
    print(f"  marked unavailable       : {stats['unavailable']}")
    print(f"  flagged out of scope     : {stats['outOfScope']}")

    if stats["quoted"] == 0:
        print("\n  No row carries a supplier's own buy price. A margin cannot be")
        print("  computed from this catalog, and this tool will not invent one.")

    print(f"\nwhat it CAN tell you: the most to pay for a {target:.0f}% margin")
    print(f"{'shelf':>9} {'max buy':>9}  {'category':18s} product")
    print("-" * 92)
    for r in sorted(rows, key=lambda x: -x["shelf"])[:top]:
        print(f"{r['shelf']:>9.0f} {max_buy(r['shelf'], target):>9.0f}  "
              f"{r['category'][:18]:18s} {r['name'][:44]}")

    cats: dict[str, int] = {}
    for r in rows:
        cats[r["category"]] = cats.get(r["category"], 0) + 1
    print("\nusable shelf prices by category:")
    for cat, n in sorted(cats.items(), key=lambda kv: -kv[1]):
        print(f"  {cat:22s} {n:>5}")

    rights = {r["rights"] for r in rows if r["rights"]}
    if rights:
        print("\nimage rights recorded on these rows:")
        for r_ in sorted(rights):
            print(f"  {r_}")

    print("\nthe shelf price is real. The buy price is not in this catalog.")
    print("Ask the supplier for it; docs/SUPPLIER-LETTER-AR.md already does.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
