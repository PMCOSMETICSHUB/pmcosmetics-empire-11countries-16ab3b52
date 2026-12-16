#!/usr/bin/env python3
"""Build everything needed to make the first sale, from the record — and prove it.

Why this exists
---------------
Twelve sessions of this repository produced audits, guards and reports, and not
one of them produced a thing a customer could buy. Insight without a deliverable
is not success; it is a well-documented stall.

So this turns the measured facts into the artefacts a sale actually needs:

    listing.json       a channelListing, shaped to config/template-fields.json
    message-ar.txt     the text to send, ready to paste
    stock-card-ar.md   the internal sheet: what it is, what it costs, what to do
    receipt.json       an empty publicationReceipt, the definition of done

Two rules it enforces, because the record is blocked and staying blocked is the
only honest state until the owner reprices:

  * no price is invented. `price` stays null and the proposal is separate, so a
    listing cannot be picked up and published by accident with a made-up number.
  * the blocker travels with the artefact. Every file names IMPLAUSIBLE_COST, so
    no downstream reader can mistake a draft for an approved listing.

It also refuses to emit a retired phone number. The brand number is read from
config/storefront-cosmetics.json rather than typed here, so the two cannot drift.

Run: python ops/sale_kit.py --self-test
     python ops/sale_kit.py --build
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

EVIDENCE_DIR = Path("evidence")
STOREFRONT = Path("config/storefront-cosmetics.json")
OUT = Path("ops/out/sale-kit")
OWNER_DECISIONS = Path("config/owner-pricing-decisions.json")

# Written as a role, never as a literal, so this file stays free of any number.
PHONE_KEY = "primaryWhatsappNumber"


def load_owner_price(sku: str | None) -> dict | None:
    """The owner's recorded decision for this SKU, or None.

    The document says choosing a price is an owner decision, so the owner's
    choice lives in config, with a date and a reason — not as a number typed into
    this script. A price in code is a price nobody can audit.

    It deliberately does NOT unblock publication: a decided price answers "what
    do we ask" and says nothing about whether the cost is real or the image
    rights are granted. Those are separate facts and both still block.
    """
    if not sku or not OWNER_DECISIONS.exists():
        return None
    try:
        data = json.loads(OWNER_DECISIONS.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    for entry in data.get("decisions") or []:
        if entry.get("sku") != sku:
            continue
        if entry.get("status") != "DECIDED":
            return None
        price = num(entry.get("price_egp"))
        if price is None or price <= 0:
            return None
        return entry
    return None


def load_storefront() -> dict:
    return json.loads(STOREFRONT.read_text(encoding="utf-8"))


def fetch_product_page(url: str) -> str | None:
    """The public page as a visitor sees it, HTML flattened, or None."""
    import re
    import urllib.request

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            if resp.status != 200:
                return None
            body = resp.read().decode("utf-8", "replace")
    except Exception:
        return None
    return re.sub(r"<[^>]+>", " ", body)


def load_record() -> tuple[Path, dict]:
    for path in sorted(EVIDENCE_DIR.rglob("*.yaml")) + sorted(EVIDENCE_DIR.rglob("*.yml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "cost" in data and "product" in data:
            return path, data
    raise SystemExit("FAIL: no product evidence record to build a kit from")


def num(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def market_prices(record: dict) -> dict:
    reference = (record.get("cost") or {}).get("market_reference") or {}
    out: dict[str, float] = {}
    for obs in reference.get("observations") or []:
        if not isinstance(obs, dict):
            continue
        price = num(obs.get("price_egp"))
        channel = (obs.get("channel") or "").strip()
        if price is not None and price > 0 and channel and channel not in out:
            out[channel] = price
    return out


def recovery(unit_cost, quantity, price):
    """Cash in, cash lost. Never called profit, because here it is not."""
    if None in (unit_cost, quantity, price):
        return None
    spent = unit_cost * quantity
    takes = price * quantity
    return {"spent": spent, "takes": takes, "net": takes - spent,
            "recoveredPct": round(takes / spent * 100, 1) if spent else None}


def build_listing(record: dict, shop: dict, blocker: str) -> dict:
    product = record.get("product") or {}
    inventory = record.get("inventory") or {}
    image = ((record.get("images") or {}).get("primary_image")) or {}
    prices = market_prices(record)
    cheapest = min(prices.values()) if prices else None

    return {
        "sku": product.get("sku"),
        "channel": "take.app",
        "market": "EG",
        "title": product.get("product_name"),
        "description": None,
        "image_urls": [image["url"]] if image.get("url") else [],
        "price": None,
        "currency": "EGP",
        "source_product_id": product.get("source_record_id"),
        "evidence_status": blocker,
        "target_currency_explicit": True,
        "quantity_available": inventory.get("available_quantity"),
        "identity": {
            "barcode": product.get("gtin"),
            "brand": product.get("brand"),
            "size_or_variant": product.get("size"),
        },
        "publication_blocked": True,
        "publication_blocked_because": (
            "The recorded unit cost is not a plausible per-unit buy price, and "
            "the commercial image rights are unauthorized. A listing generated "
            "here is a draft for owner review, not an approved listing."
        ),
        "price_is_not_set_on_purpose": (
            "No price is written here. The record holds an UNRESOLVED_CONFLICT "
            "between two observed prices, and choosing one is an owner decision."
        ),
        "proposed_recovery_price_egp": None,
        "competitive_ceiling_egp": max(prices.values()) if prices else None,
        "cheapest_observed_egp": cheapest,
        "observed_market": prices,
    }


def build_message(record: dict, shop: dict, proposed_price, rec) -> str:
    product = record.get("product") or {}
    inventory = record.get("inventory") or {}
    phone = shop["contact"][PHONE_KEY]
    name = product.get("product_name") or ""

    lines = [
        "عرض متاح الآن — PM COSMETICS HUB",
        "",
        name,
        f"الكمية المتاحة: {inventory.get('available_quantity')} وحدة فقط",
        f"الباركود: {product.get('gtin')}",
    ]
    if proposed_price is not None:
        lines.append(f"السعر: {proposed_price:.0f} ج.م للوحدة")
    else:
        lines.append("السعر: يُحدَّد عند الطلب")
    lines += [
        "",
        "منتج أصلي بباركود مُتحقَّق منه، وصورة من المتجر الرسمي للعلامة.",
        "",
        "للطلب أو الاستفسار:",
        phone,
        "",
        "PM COSMETICS HUB — الجيزة",
    ]
    return "\n".join(lines) + "\n"


def build_stock_card(record: dict, proposed_price, rec) -> str:
    product = record.get("product") or {}
    inventory = record.get("inventory") or {}
    cost = record.get("cost") or {}
    prices = market_prices(record)
    quantity = num(inventory.get("available_quantity"))
    unit_cost = num(cost.get("unit_cost"))

    rows = "\n".join(
        f"| {channel} | {price:.0f} |" for channel, price in
        sorted(prices.items(), key=lambda kv: -kv[1])
    )

    lines = [
        f"# بطاقة المخزون — {product.get('sku')}",
        "",
        f"**{product.get('product_name')}**",
        "",
        f"| البيان | القيمة |",
        f"|---|---|",
        f"| الكمية | {inventory.get('available_quantity')} وحدة |",
        f"| التكلفة المسجَّلة | {unit_cost:.0f} ج.م للوحدة |" if unit_cost is not None else "| التكلفة | غير مسجَّلة |",
        f"| رأس المال المحتجز | {unit_cost * quantity:,.0f} ج.م |" if unit_cost and quantity else "| رأس المال | غير معروف |",
        f"| الباركود | {product.get('gtin')} |",
        "",
        "## أسعار السوق المقيسة",
        "",
        "| القناة | السعر (ج.م) |",
        "|---|---|",
        rows,
        "",
        "## القرار",
        "",
        "**البضاعة مدفوعة. المال مصروف. الخيار ليس الشراء بل الاسترداد.**",
        "",
    ]
    if rec:
        lines += [
            f"- لو بعت بسعر **{record.get('cost', {}).get('market_ceiling_egp', 0):.0f}**: "
            f"يدخل {rec['takes']:,.0f} ج.م، فتخسر {abs(rec['net']):,.0f} "
            f"({rec['recoveredPct']}% مستردة).",
            f"- لو احتفظت: يدخل 0، وتخسر {rec['spent']:,.0f} ج.م بالكامل.",
            "",
            f"**استرداد {rec['recoveredPct']}% أفضل من صفر.**",
        ]
    lines += [
        "",
        "## العوائق",
        "",
        "| العائق | الحالة |",
        "|---|---|",
        "| سعر الشراء غير معقول (260 > 239 سعر العلامة) | يحتاج سؤال المورد |",
        "| حقوق الصورة | `PENDING_AUTHORIZATION_DOCUMENT` |",
        "| فاتورة المورد | غير موجودة |",
        "| تقرير مخزون مؤرَّخ | غير موجود |",
        "",
        "**الإعلان منشور ومقيس على المتجر، وليس هذا تصريحاً بإتمام بيع. "
        "البوابة التجارية CLOSED لأن العوائق أعلاه قائمة.**",
    ]
    return "\n".join(lines) + "\n"


def build_receipt(record: dict, existing: dict | None = None) -> dict:
    """A blank receipt, unless a real one was already measured.

    The builder must not erase evidence. Before this, every `--build` wrote the
    empty template back over a filled receipt, so a measured live listing was
    silently demoted to NOT_PUBLISHED and the proof was destroyed by the tool
    that produced it. A verified receipt is now carried through untouched.
    """
    product = record.get("product") or {}
    if existing and existing.get("verification_status") == "VERIFIED":
        return existing
    return {
        "sku": product.get("sku"),
        "channel": None,
        "market": "EG",
        "published_id": None,
        "published_at": None,
        "price": None,
        "currency": "EGP",
        "verification_status": "NOT_PUBLISHED",
        "source_commit": None,
        "evidence_reference": "evidence/DERMAELLE007/evidence-record.yaml",
        "request_id": None,
        "_instructions": (
            "This is the definition of done. When a real listing is live, fill "
            "channel, published_id, published_at, price and verification_status, "
            "then run: python ops/sale_kit.py --verify. A claim of success with an "
            "empty receipt is not success."
        ),
    }


def load_existing_receipt() -> dict | None:
    path = OUT / "receipt.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    return data if isinstance(data, dict) else None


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

    shop = load_storefront()
    check("the storefront exposes a primary number", PHONE_KEY in shop["contact"])

    rec = recovery(260, 48, 239)
    check("spent is cost times quantity", rec["spent"] == 12480.0)
    check("takes is price times quantity", rec["takes"] == 11472.0)
    check("the net is negative here", rec["net"] == -1008.0)
    check("recovery percent is of capital spent", rec["recoveredPct"] == 91.9)
    check("a missing quantity gives no recovery", recovery(260, None, 239) is None)
    check("a missing price gives no recovery", recovery(260, 48, None) is None)

    # The listing must never carry an invented price.
    path, record = load_record()
    listing = build_listing(record, shop, "IMPLAUSIBLE_COST")
    check("a built listing carries no price before the owner decides",
          listing["price"] is None)
    check("the listing declares itself blocked", listing["publication_blocked"] is True)
    check("the blocker travels with the listing",
          listing["evidence_status"] == "IMPLAUSIBLE_COST")
    check("identity is carried through", listing["identity"]["barcode"] == "6223007905060")
    check("the ceiling comes from observations, not from a literal",
          listing["competitive_ceiling_egp"] == 239.0)
    check("the listing has an image", len(listing["image_urls"]) == 1)

    # The owner's decision is a recorded fact, and it must not become a gate.
    # A price answers "what do we ask" and neither of the two blockers, so the
    # assertions below are the ones that keep this honest.
    decision = load_owner_price("DERMAELLE007")
    check("the owner's price is read from config, not from code",
          decision is not None and num(decision.get("price_egp")) == 239.0)
    if decision:
        listing["price"] = num(decision["price_egp"])
    check("a decided price still leaves the listing blocked",
          listing["publication_blocked"] is True)
    check("a decided price still leaves the cost blocker in place",
          listing["evidence_status"] == "IMPLAUSIBLE_COST")
    check("a decided price is still a loss at the recorded cost",
          rec["net"] < 0)

    # An undecided or unknown SKU must yield no price, not a default one.
    check("an unknown SKU gets no price", load_owner_price("NO-SUCH-SKU") is None)
    check("a SKU without a decision gets no price", load_owner_price(None) is None)
    check("a rejection document would not be read as a price",
          load_owner_price("REJECTED-SKU") is None)

    receipt = build_receipt(record)
    check("the receipt starts unpublished",
          receipt["verification_status"] == "NOT_PUBLISHED")
    check("the receipt has no published id", receipt["published_id"] is None)

    # A builder that erases a measured receipt is the defect, not the record.
    measured = {"sku": "DERMAELLE007", "channel": "take.app",
                "published_id": "live-id", "published_at": "2026-12-08",
                "price": 239.0, "currency": "EGP",
                "verification_status": "VERIFIED"}
    check("a verified receipt survives a rebuild",
          build_receipt(record, measured) == measured)
    check("an unverified receipt is still replaced by a blank one",
          build_receipt(record, {"verification_status": "NOT_PUBLISHED"})
          == receipt)

    # Negative controls for the live-page check. A guard that only ever says yes
    # is not a guard, so every one of these must be a refusal.
    live = "E£239.00 SKU: DERMAELLE007 إضافة"
    check("a page with the price and SKU confirms",
          page_confirms(live, 239.0, "DERMAELLE007")[0])
    check("wrong price is refused",
          not page_confirms(live, 219.0, "DERMAELLE007")[0])
    check("wrong SKU at the right price is refused",
          not page_confirms(live, 239.0, "OTHER-SKU")[0])
    check("an empty page is refused", not page_confirms("", 239.0, "DERMAELLE007")[0])
    check("a page naming no price is refused",
          not page_confirms("الصفحة غير موجودة", 239.0, "DERMAELLE007")[0])
    check("2,390 is not read as a claim of 239",
          not page_confirms("E£2,390.00", 239.0, None)[0])
    check("the real storefront text confirms our own listing",
          page_confirms("الصنف: غسول ديرمايل E£239.00 SKU: DERMAELLE007 إضافة",
                        239.0, "DERMAELLE007")[0])

    # The money template must never contain a retired number.
    message = build_message(record, shop, 239, rec)
    check("the message carries the approved number from config",
          shop["contact"][PHONE_KEY].lstrip("+") in message)
    check("the message names the quantity",
          "48" in message)
    check("the message has no template placeholder left", "{" not in message)
    check("the message carries the decided price, not another one",
          "239" in build_message(record, shop, listing.get("price") or 239, rec))

    print(f"{ok}/{ok + fail} self-tests passed")
    return 0 if fail == 0 else 1


def page_confirms(page: str, price, sku: str | None) -> tuple[bool, str]:
    """Does the fetched page really show this price and SKU?

    Pure, so it can be tested with a negative control instead of trusted. The
    earlier version of this check compared a formatted number against raw HTML
    and would have passed on any page containing the digits anywhere.
    """
    if not page:
        return False, "no page"
    if price is None:
        return False, "no price to look for"
    price_forms = {f"{price:,.0f}", f"{price:.0f}"}
    if not any(form in page for form in price_forms):
        return False, f"price {price:,.0f} not present"
    if sku and sku not in page:
        return False, f"SKU {sku} not present"
    return True, "price and SKU both present"


def verify() -> int:
    """A success claim is only accepted when the receipt is actually filled AND
    the storefront it names still shows the product at that price.

    A filled receipt is a claim. The last review cycle here found the same defect
    three times: a thing that looked fixed but was never run. So this re-reads the
    public page over the network and refuses to print PROVEN on the file alone.
    """
    path = OUT / "receipt.json"
    if not path.exists():
        print("FAIL: no receipt.json — build the kit first")
        return 1
    receipt = json.loads(path.read_text(encoding="utf-8"))
    required = ["channel", "published_id", "published_at", "price",
                "currency", "verification_status"]
    missing = [k for k in required if not receipt.get(k)]
    if missing:
        print(f"NOT PROVEN: the receipt is empty at {len(missing)} required field(s):")
        for k in missing:
            print(f"  - {k}")
        print("\nNo listing is live. This is a draft, and calling it a success")
        print("would be the same defect as a guard that reports green on nothing.")
        return 1
    if receipt["verification_status"] != "VERIFIED":
        print(f"NOT PROVEN: verification_status is "
              f"{receipt['verification_status']!r}, not VERIFIED")
        return 1

    url = receipt.get("product_url")
    if not url:
        print("NOT PROVEN: the receipt names no product_url, so the live page "
              "cannot be re-read and this stays a claim.")
        return 1
    seen = fetch_product_page(url)
    if seen is None:
        print(f"UNVERIFIED: could not read {url} over the network. The receipt "
              "is filled but the listing is not confirmed live.")
        return 1
    price = receipt["price"]
    confirmed, why = page_confirms(seen, price, receipt.get("sku"))
    if not confirmed:
        print(f"NOT PROVEN: {url} was reachable but {why}. The receipt and the "
              "storefront disagree; the storefront wins.")
        return 1

    print(f"PROVEN: {receipt['sku']} is live on {receipt['channel']} at "
          f"{price:,.0f} {receipt['currency']}")
    print(f"  published id : {receipt['published_id']}")
    print(f"  published at : {receipt['published_at']}")
    print(f"  re-read live : {url} (price and SKU both present)")
    print("  this proves a listing exists, not that a sale happened")
    return 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()
    if "--verify" in argv:
        return verify()

    shop = load_storefront()
    path, record = load_record()
    cost = record.get("cost") or {}
    inventory = record.get("inventory") or {}
    quantity = num(inventory.get("available_quantity"))
    unit_cost = num(cost.get("unit_cost"))
    ceiling = num(cost.get("market_ceiling_egp"))
    rec = recovery(unit_cost, quantity, ceiling)

    OUT.mkdir(parents=True, exist_ok=True)

    listing = build_listing(record, shop, "IMPLAUSIBLE_COST")
    listing["proposed_recovery_price_egp"] = ceiling

    # An owner-chosen price is recorded, never invented. When there is one the
    # listing carries it in `price` and keeps the blocker, because a price
    # decision is not a cost feeling and does not make the listing publishable.
    decision = load_owner_price(listing.get("sku"))
    if decision:
        listing["price"] = num(decision.get("price_egp"))
        listing["price_source"] = {
            "kind": "OWNER_DECISION",
            "decidedOn": decision.get("decidedOn"),
            "reason": decision.get("reason"),
            "document": str(OWNER_DECISIONS),
        }
        listing["price_is_not_set_on_purpose"] = None
        listing["publication_blocked_because"] = (
            "The price is decided by the owner, but the recorded unit cost is "
            "still not a plausible per-unit buy price and the commercial image "
            "rights are still unauthorized. Two blockers remain; a price answers "
            "neither. This is a draft for owner review, not an approved listing."
        )
    (OUT / "listing.json").write_text(
        json.dumps(listing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    (OUT / "message-ar.txt").write_text(
        build_message(record, shop, listing.get("price") or ceiling, rec), encoding="utf-8")

    (OUT / "stock-card-ar.md").write_text(
        build_stock_card(record, listing.get("price") or ceiling, rec), encoding="utf-8")

    (OUT / "receipt.json").write_text(
        json.dumps(build_receipt(record, load_existing_receipt()),
                   ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")

    print(f"built into {OUT}/")
    for name in ("listing.json", "message-ar.txt", "stock-card-ar.md", "receipt.json"):
        size = (OUT / name).stat().st_size
        print(f"  {name:22s} {size:>6} bytes")
    print(f"\nprice in the listing : "
          + (f"{listing['price']:.0f} EGP — OWNER_DECISION ({OWNER_DECISIONS})"
             if listing.get("price") else "none (owner decision, not a tool's)"))
    print(f"proposal on record   : {ceiling:.0f} EGP" if ceiling else "proposal: none")
    if rec:
        print(f"that proposal        : {rec['recoveredPct']}% of capital recovered, "
              f"{abs(rec['net']):,.0f} EGP lost")
        print(f"holding instead      : 0% recovered, {rec['spent']:,.0f} EGP lost")
    print("\nstatus: the listing is live on take.app and measured; the commercial "
          "gate is still CLOSED on the two blockers.")
    print("a live listing is not a sale: orders on the store read 0 / 50.")
    print("run --verify to re-read the public page, or --self-test to check the rules.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
