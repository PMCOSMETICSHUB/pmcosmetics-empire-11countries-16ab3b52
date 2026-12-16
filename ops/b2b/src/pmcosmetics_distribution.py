"""PMCOSMETICS — حزمة التوزيع التجاري الجماعي (B2B) وفحص الجاهزية للتشغيل.

مكتبة بايثون القياسية فقط (لا اعتماديات خارجية). كل المدخلات ملفات محلية.
المبدأ: البوابات مغلقة افتراضياً (fail-closed) ولا يُنشر منتج ناقص الأدلة.
"""
import csv
import glob
import hashlib
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "out")

CHANNEL_CAP = {
    "shopify": 5000,
    "woocommerce": 1000,
    "salla.hidden_draft": 500,
    "csv.images_csv": 5000,
    "whatsapp.catalog_text": 30,
}


# ---------------------------------------------------------------- أدوات مساعدة
def normalize_gtin(value):
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) == 14 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 12:
        digits = "0" + digits
    if len(digits) not in (8, 13, 14) or not digits:
        return ""
    body, check = digits[:-1], int(digits[-1])
    total = 0
    for i, ch in enumerate(reversed(body)):
        total += int(ch) * (3 if i % 2 == 0 else 1)
    return digits if (10 - total % 10) % 10 == check else ""


def normalize_sku(value):
    sku = re.sub(r"[^A-Za-z0-9._-]", "", str(value or "").strip().upper())
    return sku[:40]


def num(value):
    try:
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return 0.0


def is_true(value):
    return str(value).strip().lower() in ("true", "1", "yes", "نعم")


def money(value, currency="EGP"):
    return f"{value:,.2f} {currency}".replace(".00 ", " ")


# ---------------------------------------------------------------- المنتجات
def load_products(path=None):
    rows = []
    for file in sorted(glob.glob(path or os.path.join(DATA, "products*.csv"))):
        with open(file, newline="", encoding="utf-8-sig") as handle:
            rows.extend(reader_row for reader_row in csv.DictReader(handle))
    return rows


def match_group(product, groups):
    haystack = f"{product.get('name','')} {product.get('category','')}".lower()
    for group in groups:
        terms = [t.lower() for t in group.get("match", []) if t]
        if terms and any(t in haystack for t in terms):
            return group
    return None


def evaluate_product(product, groups, seen_skus, seen_gtins):
    reasons = []
    sku = normalize_sku(product.get("sku"))
    gtin = normalize_gtin(product.get("gtin"))
    stock = num(product.get("pm_stock"))
    cost = num(product.get("pm_cost_egp"))
    image = str(product.get("image_evidence_url", "")).strip()
    provenance = str(product.get("source_type", "")).strip()
    authorization = str(product.get("authorization_status", "")).strip().lower()
    status = str(product.get("status", "")).strip()
    publish_gate = str(product.get("publish_gate", "")).strip()
    group = match_group(product, groups)
    approved = product.get("scope") == "approved"

    if not sku:
        reasons.append("MISSING_SKU")
    elif sku in seen_skus:
        reasons.append("DUPLICATE_SKU")
    else:
        seen_skus.add(sku)
    if not str(product.get("name", "")).strip():
        reasons.append("MISSING_NAME")
    if not str(product.get("gtin", "")).strip():
        reasons.append("MISSING_GTIN")
    elif not gtin:
        reasons.append("GTIN_INVALID_CHECKSUM")
    elif gtin in seen_gtins:
        reasons.append("DUPLICATE_GTIN")
    else:
        seen_gtins.add(gtin)
    if not image:
        reasons.append("MISSING_EXACT_IMAGE")
    if stock <= 0:
        reasons.append("MISSING_PM_STOCK")
    if cost <= 0:
        reasons.append("MISSING_ACQUISITION_COST")
    if not provenance or provenance.lower() == "unresolved":
        reasons.append("PROVENANCE_NOT_VERIFIED")
    if authorization.startswith("required"):
        if not authorization.endswith(":verified"):
            reasons.append("AUTHORIZATION_NOT_VERIFIED")
    if not approved and (not group or not group.get("commercial")):
        reasons.append("NOT_IN_APPROVED_CATALOG")
        group = None
    if status.lower() == "archived":
        reasons.append("ARCHIVED")
    if publish_gate != "Publish-Ready":
        reasons.append("EVIDENCE_GATE_CLOSED")
    return {
        "sku": sku,
        "name": str(product.get("name", "")).strip(),
        "gtin": gtin,
        "group": (group or {}).get("id", "unmatched"),
        "stock": stock,
        "cost": cost,
        "image": image,
        "ready": not reasons,
        "reasons": reasons,
    }


# ---------------------------------------------------------------- التسعير
def price_for(product, group, rules):
    cost = product["cost"]
    tiers = (group or {}).get("wholesale_tiers") or rules.get("default_tiers", [])
    tiers = sorted(tiers, key=lambda t: t.get("min_qty", 0))
    result = []
    for tier in tiers:
        factor = num(tier.get("price_of_retail", group.get("retail_factor", 2.0)))
        retail = round(cost * factor, 2)
        result.append({
            "tier": tier.get("id", f"QTY{tier.get('min_qty', 0)}"),
            "min_qty": int(tier.get("min_qty", 1)),
            "unit_retail": retail,
            "compare_at": round(retail * num(group.get("compare_at_factor", 1.25)), 2),
            "unit_b2b": round(cost * num(tier.get("b2b_factor", 1.25)), 2),
        })
    return result


# ---------------------------------------------------------------- الحزمة
def build(distributor, region, rules, catalog, groups):
    by_id = {g.get("id"): g for g in groups}
    items, blocked = [], []
    for product in catalog:
        group = by_id.get(product["group"])
        if not product["ready"]:
            blocked.append({"sku": product["sku"], "reasons": product["reasons"]})
            continue
        if not group or not group.get("commercial"):
            blocked.append({"sku": product["sku"], "reasons": ["NOT_APPROVED_FOR_COMMERCIAL"]})
            continue
        if region not in group.get("regions", []):
            blocked.append({"sku": product["sku"], "reasons": ["REGION_NOT_APPROVED"]})
            continue
        tiers = price_for(product, group, rules)
        lines = []
        for tier in tiers:
            qty = int(tier["min_qty"])
            pack_size = int((group or {}).get("pack_size", 1)) or 1
            packs = -(-qty // pack_size)
            lines.append({
                "tier": tier["tier"],
                "min_qty": qty,
                "packs": packs,
                "lots": max(0, min(int(product["stock"]) // pack_size, int(tier.get("lot_cap", 10 ** 6)))),
                "unit_b2b": tier["unit_b2b"],
                "line_total": round(packs * tier["unit_b2b"], 2),
            })
        items.append({
            "sku": product["sku"],
            "name": product["name"],
            "group": group["id"],
            "group_title": group.get("title", group["id"]),
            "gtin": product["gtin"],
            "image": product["image"],
            "stock": int(product["stock"]),
            "region": region,
            "tiers": tiers,
            "lines": lines,
            "max_units": min(int(product["stock"]), CHANNEL_CAP["shopify"]),
        })
    return items, blocked


def channel_readiness(items, blocked, rules):
    checks = []
    reachable = sum(min(i["stock"], CHANNEL_CAP[c]) for i in items for c in CHANNEL_CAP)
    for channel, cap in CHANNEL_CAP.items():
        units = sum(min(i["stock"], cap) for i in items)
        checks.append({
            "channel": channel,
            "cap": cap,
            "units_available": units,
            "ok": units > 0 and not blocked_blocks(items, blocked, rules, channel),
        })
    return {"units_capacity_total": reachable, "channels": checks}


def blocked_blocks(items, blocked, rules, channel):
    strict = rules.get("strict_channels", ["shopify", "woocommerce", "salla.hidden_draft"])
    return channel in strict and bool(blocked)


# ---------------------------------------------------------------- الطباعة
def render_overview_md(pack):
    lines = [f"# {pack['brand']} — حزمة توزيع {pack['region']}", ""]
    lines.append(f"- الموزع: {pack['distributor']['name']}")
    lines.append(f"- العملة: {pack['currency']} | تاريخ التوليد: {pack['generated_at']}")
    lines.append(f"- منتجات جاهزة: {len(pack['items'])} | محجوبة: {len(pack['blocked'])}")
    lines.append("")
    lines.append("| SKU | المنتج | مجموعة | مخزون | B2B/وحدة |")
    lines.append("|---|---|---|---:|---:|")
    for item in pack["items"]:
        b2b = item["tiers"][0]["unit_b2b"] if item["tiers"] else 0
        lines.append(f"| `{item['sku']}` | {item['name']} | {item['group_title']} | {item['stock']} | {money(b2b, pack['currency'])} |")
    return "\n".join(lines) + "\n"


def render_whatsapp(pack):
    header = (
        f"*{pack['brand']}* — عرض تجاري جملة\n"
        f"الموزع: {pack['distributor']['name']} | {pack['region']}\n"
        f"ساري لمدة {pack['validity_days']} يوماً من تاريخ العرض.\n"
    )
    blocks = []
    for item in pack["items"]:
        lines = [f"*{item['name']}*", f"كود: {item['sku']} | باركود: {item['gtin']}"]
        for tier in item["tiers"]:
            lines.append(f"• {tier['min_qty']}+ قطعة: {money(tier['unit_b2b'], pack['currency'])}/قطعة")
        if item["lines"]:
            best = max(item["lines"], key=lambda l: l["lines"] if "lines" in l else l["packs"])
            lines.append(f"متاح للتسليم: {item['stock']} قطعة")
        blocks.append("\n".join(lines))
    footer = f"للطلب: {pack['distributor']['phone']} | {pack['distributor']['catalog_url']}"
    text, parts = header, []
    for block in blocks:
        if len(text) + len(block) + len(footer) + 8 > 3800:
            parts.append(text.rstrip())
            text = header
        text += "\n\n" + block
    text += "\n\n" + footer
    parts.append(text)
    return parts


def render_platform_csv(pack, channel):
    import io
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    if channel == "shopify":
        writer.writerow(["Handle", "Title", "Variant SKU", "Variant Barcode", "Variant Price", "Variant Compare At Price", "Variant Inventory Qty", "Image Src", "Status", "Tags"])
        for item in pack["items"]:
            tier = item["tiers"][0] if item["tiers"] else {"unit_retail": 0, "compare_at": 0}
            handle = re.sub(r"[^a-z0-9]+", "-", item["name"].lower()).strip("-")[:50]
            writer.writerow([handle, item["name"], item["sku"], item["gtin"], tier["unit_retail"], tier["compare_at"], item["stock"], item["image"], "draft", f"pm,{item['group']}"])
    elif channel == "woocommerce":
        writer.writerow(["sku", "name", "regular_price", "sale_price", "stock_quantity", "images", "short_description", "status"])
        for item in pack["items"]:
            tier = item["tiers"][0] if item["tiers"] else {"unit_retail": 0}
            writer.writerow([item["sku"], item["name"], tier["unit_retail"], "", item["stock"], item["image"], f"GTIN {item['gtin']}", "draft"])
    elif channel == "salla.hidden_draft":
        writer.writerow(["sku", "name", "gtin", "price", "quantity", "image_url", "status"])
        for item in pack["items"]:
            tier = item["tiers"][0] if item["tiers"] else {"unit_retail": 0}
            writer.writerow([item["sku"], item["name"], item["gtin"], tier["unit_retail"], min(item["stock"], CHANNEL_CAP[channel]), item["image"], "hidden"])
    elif channel == "csv.images_csv":
        writer.writerow(["sku", "image_url"])
        for item in pack["items"]:
            writer.writerow([item["sku"], item["image"]])
    return buffer.getvalue()


def checksum(pack):
    body = json.dumps({k: v for k, v in pack.items() if k != "checksum"}, sort_keys=True)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def build_pack(distributor, region="EG", business_type="wholesale"):
    rules = json.load(open(os.path.join(DATA, "commercial-rules.json"), encoding="utf-8"))
    groups = json.load(open(os.path.join(DATA, "catalog-groups.json"), encoding="utf-8"))["groups"]
    seen_skus, seen_gtins = set(), set()
    catalog = [evaluate_product(p, groups, seen_skus, seen_gtins) for p in load_products()]
    items, blocked = build(distributor, region, rules, catalog, groups)
    pack = {
        "brand": "PMCOSMETICS HUB",
        "generated_at": __import__("datetime").datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "region": region,
        "currency": rules.get("currency", "EGP"),
        "validity_days": int(rules.get("validity_days", 14)),
        "distributor": distributor,
        "business_type": business_type,
        "items": items,
        "blocked": blocked,
        "readiness": channel_readiness(items, blocked, rules),
    }
    pack["checksum"] = checksum(pack)
    return pack


def write_pack(pack, out_dir=OUT):
    os.makedirs(out_dir, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", pack["distributor"].get("slug", pack["distributor"]["name"]).lower()).strip("-")
    prefix = f"{slug}-{pack['region'].lower()}"
    files = {
        f"{prefix}-overview.md": render_overview_md(pack),
        f"{prefix}-pack.json": json.dumps(pack, ensure_ascii=False, indent=2),
    }
    for index, text in enumerate(render_whatsapp(pack), 1):
        files[f"{prefix}-whatsapp-{index:02d}.txt"] = text
    for channel in ("shopify", "woocommerce", "salla.hidden_draft", "csv.images_csv"):
        files[f"{prefix}-{channel.replace('.', '-')}.csv"] = render_platform_csv(pack, channel)
    written = []
    for name, content in files.items():
        path = os.path.join(out_dir, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        written.append(name)
    summary = {
        "distributor": pack["distributor"]["name"],
        "region": pack["region"],
        "ready_products": len(pack["items"]),
        "blocked_products": len(pack["blocked"]),
        "files": written,
        "readiness": pack["readiness"],
        "checksum": pack["checksum"],
    }
    with open(os.path.join(out_dir, f"{prefix}-summary.json"), "w", encoding="utf-8") as handle:
        json.dump(summary, handle, ensure_ascii=False, indent=2)
    return summary


if __name__ == "__main__":
    print("استخدم src/export_batch.py أو src/run_all.py")
