#!/usr/bin/env python3
"""Which single product is closest to being sellable, and what exactly stops it?

The gate is CLOSED at 0 of 73, which is correct and useless on its own: it says
"nothing can sell" without saying what to do on Monday morning. A project that
cannot name its next step is not viable no matter how many guards it has.

This ranks every product by how many blocking requirements it still fails, so
the cheapest path to a first real sale is visible. It is a planner, not a gate:
it never opens anything, and it never marks a record publishable.

Each requirement is one of the rules the evidence package already enforces, and
each failure names what would clear it.

Run: python ops/first_sale_path.py
     python ops/first_sale_path.py --self-test
     python ops/first_sale_path.py --json
"""
from __future__ import annotations

import json
import os
import sys

RECORDS_DIR = "evidence"

# requirement id, human name, and what clears it
REQUIREMENTS = [
    ("gtin", "GTIN valid and evidenced",
     "a GTIN whose GS1 mod-10 check digit matches, read from a named source"),
    ("image", "Official image verified by bytes",
     "download the brand's image and record its sha256 and dimensions"),
    ("image_rights", "Commercial image rights",
     "a supplier authorization document naming PM channels"),
    ("supplier", "Supplier verified",
     "supplier identity confirmed and recorded"),
    ("invoice", "Supplier invoice on file",
     "the invoice number, date and file for the batch"),
    ("stock", "Stock verified from a dated report",
     "a dated stock report file, not a snapshot value"),
    ("cost", "Cost below market ceiling",
     "a cost that leaves a sellable price at or below the market ceiling"),
    ("price", "An approved sale price",
     "one price that is above cost and at or below the ceiling"),
]


def parse_yaml_flat(path: str) -> dict:
    """Read the fields this planner needs without a YAML dependency.

    The records are hand-written YAML with two-space nesting. Only a handful of
    paths matter here, so they are found by their indented key rather than by
    parsing the whole document, and a field that is absent stays absent.
    """
    values: dict[str, str] = {}
    stack: list[tuple[int, str]] = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            line = raw.rstrip("\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            indent = len(line) - len(line.lstrip())
            body = line.strip()
            if ":" not in body:
                continue
            key, _, rest = body.partition(":")
            key = key.strip()
            rest = rest.strip()
            while stack and stack[-1][0] >= indent:
                stack.pop()
            dotted = ".".join([k for _, k in stack] + [key])
            stack.append((indent, key))
            if rest and rest not in ("[]", "{}"):
                values[dotted] = rest.strip('"').strip("'")
    return values


def truthy(value: str | None) -> bool:
    return str(value).strip().lower() in {"true", "yes"}


def evaluate(values: dict) -> dict[str, dict]:
    """Per requirement: does this record satisfy it, and what is missing?"""
    out = {}

    gtin_ok = (truthy(values.get("gtin_verification.checksum.checksum_valid"))
               and truthy(values.get("gtin_verification.final_verification.verified")))
    out["gtin"] = {"ok": gtin_ok, "because": values.get("gtin_verification.final_verification.status", "absent")}

    image_ok = (truthy(values.get("images.images_verified"))
                and bool(values.get("images.primary_image.sha256"))
                and bool(values.get("images.primary_image.width")))
    out["image"] = {"ok": image_ok,
                    "because": values.get("images.primary_image.verification.status", "absent")}

    rights = values.get("images.primary_image.rights_status", "")
    out["image_rights"] = {"ok": rights.upper() not in ("", "PENDING_AUTHORIZATION_DOCUMENT"),
                           "because": rights or "absent"}

    out["supplier"] = {"ok": truthy(values.get("supplier.supplier_verified")),
                       "because": values.get("supplier.verification_basis", "absent")}

    out["invoice"] = {"ok": bool(values.get("supplier.invoice.invoice_number")),
                      "because": values.get("supplier.invoice.verification.status", "absent")}

    stock_ok = bool(values.get("inventory.stock_report.snapshot_date"))
    out["stock"] = {"ok": stock_ok,
                    "because": values.get("inventory.stock_report.verification.status", "absent")}

    cost = _num(values.get("cost.unit_cost"))
    ceiling = _num(values.get("cost.market_ceiling_egp"))
    cost_ok = cost is not None and ceiling is not None and cost < ceiling
    out["cost"] = {"ok": cost_ok,
                   "because": f"cost {cost} vs ceiling {ceiling}" if cost is not None else "no cost recorded"}

    price_ok = _num(values.get("pricing.approved_price_egp")) is not None
    price_ok = price_ok and cost_ok and _num(values.get("pricing.approved_price_egp")) > cost
    out["price"] = {"ok": price_ok,
                    "because": values.get("pricing.status", "absent")}

    return out


def _num(value: str | None):
    if value is None:
        return None
    try:
        return float(str(value).strip().strip('"'))
    except ValueError:
        return None


def rank(records: list[dict]) -> list[dict]:
    for r in records:
        failing = [k for k, v in r["checks"].items() if not v["ok"]]
        r["blocking"] = failing
        r["blockingCount"] = len(failing)
        r["publishable"] = not failing
    return sorted(records, key=lambda r: (r["blockingCount"], r["sku"]))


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

    complete = {
        "gtin_verification.checksum.checksum_valid": "true",
        "gtin_verification.final_verification.verified": "true",
        "images.images_verified": "true",
        "images.primary_image.sha256": "abc",
        "images.primary_image.width": "1080",
        "images.primary_image.rights_status": "AUTHORIZED",
        "supplier.supplier_verified": "true",
        "supplier.invoice.invoice_number": "INV-1",
        "inventory.stock_report.snapshot_date": "2026-12-01",
        "cost.unit_cost": "100",
        "cost.market_ceiling_egp": "239",
        "pricing.approved_price_egp": "199",
    }
    r = evaluate(complete)
    check("a fully evidenced record passes every requirement",
          all(v["ok"] for v in r.values()),
          [k for k, v in r.items() if not v["ok"]])

    # The real defect: cost at or above the ceiling has no sellable price.
    at_ceiling = dict(complete, **{"cost.unit_cost": "239"})
    check("cost equal to the ceiling fails", not evaluate(at_ceiling)["cost"]["ok"])
    above = dict(complete, **{"cost.unit_cost": "260"})
    check("cost above the ceiling fails", not evaluate(above)["cost"]["ok"])
    check("a price below cost fails",
          not evaluate(dict(complete, **{"pricing.approved_price_egp": "50"}))["price"]["ok"])

    # Pending rights must never read as authorised.
    pending = dict(complete, **{"images.primary_image.rights_status": "PENDING_AUTHORIZATION_DOCUMENT"})
    check("pending rights are not authorised", not evaluate(pending)["image_rights"]["ok"])
    check("an absent rights field is not authorised",
          not evaluate({**complete, "images.primary_image.rights_status": ""})["image_rights"]["ok"])

    # A missing field is a failure, never a silent pass.
    check("no cost recorded fails", not evaluate({})["cost"]["ok"])
    check("no invoice recorded fails", not evaluate({})["invoice"]["ok"])
    check("no stock report fails", not evaluate({})["stock"]["ok"])

    # Ranking puts the closest to sale first.
    ranked = rank([
        {"sku": "FAR", "checks": {"a": {"ok": False}, "b": {"ok": False}}},
        {"sku": "NEAR", "checks": {"a": {"ok": True}, "b": {"ok": False}}},
        {"sku": "DONE", "checks": {"a": {"ok": True}}},
    ])
    check("fewest blockers first", [r["sku"] for r in ranked] == ["DONE", "NEAR", "FAR"],
          [r["sku"] for r in ranked])
    check("a complete record is publishable", ranked[0]["publishable"] is True)

    print(f"{ok}/{ok + fail} self-tests passed")
    return 0 if fail == 0 else 1


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()

    if not os.path.isdir(RECORDS_DIR):
        print(f"UNVERIFIED: {RECORDS_DIR}/ is not readable here")
        return 2

    records = []
    for name in sorted(os.listdir(RECORDS_DIR)):
        record = os.path.join(RECORDS_DIR, name, "evidence-record.yaml")
        if not os.path.isfile(record):
            continue
        values = parse_yaml_flat(record)
        records.append({
            "sku": values.get("product.sku", name),
            "file": record,
            "checks": evaluate(values),
        })

    if not records:
        print(f"UNVERIFIED: no evidence-record.yaml found under {RECORDS_DIR}/")
        return 2

    ranked = rank(records)
    best = ranked[0]

    print(f"evidence records read: {len(records)}")
    print(f"publishable now      : {sum(1 for r in ranked if r['publishable'])} of {len(ranked)}\n")
    print(f"{'sku':24s} {'blockers':>8s}  what is missing")
    print("-" * 88)
    for r in ranked:
        print(f"{r['sku'][:24]:24s} {r['blockingCount']:>8}  "
              f"{', '.join(r['blocking']) if r['blocking'] else 'nothing — sellable'}")

    print(f"\nclosest to a real sale: {best['sku']}")
    for req_id in best["blocking"]:
        label, fix = next((n, f) for r, n, f in REQUIREMENTS if r == req_id)
        print(f"  needs: {label}")
        print(f"         cleared by: {fix}")
        print(f"         now: {best['checks'][req_id]['because']}")

    print("\nthis planner opens nothing. The commercial gate stays CLOSED;")
    print("it only says which single requirement to fix first.")

    if "--json" in argv:
        print(json.dumps({"publishable": sum(1 for r in ranked if r['publishable']),
                          "total": len(ranked),
                          "closest": best["sku"],
                          "blocking": best["blocking"]}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
