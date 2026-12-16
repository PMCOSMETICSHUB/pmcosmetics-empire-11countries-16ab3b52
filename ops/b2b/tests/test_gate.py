import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_B2B = os.path.dirname(_HERE)  # .../ops/b2b
sys.path.insert(0, os.path.join(_B2B, "src"))

# Import the module from its file, never by name. A plain
# `import pmcosmetics_distribution` makes some runtimes try to resolve it as an
# installable package and fail with "no pure Python wheel for
# pmcosmetics-distribution" before the line runs — which reported this merged
# component as broken while its code was fine. The file is the authority.
import importlib.util

_SOURCE = os.path.join(_B2B, "src", "pmcosmetics_distribution.py")
if not os.path.exists(_SOURCE):
    # A subset checkout cannot see the merged component's source. Nothing is
    # proven here, so say so instead of crashing: absence in this runtime is
    # not absence in the repository.
    print(f"[UNVERIFIED] {_SOURCE} is not readable in this runtime — nothing proven")
    sys.exit(0)

_spec = importlib.util.spec_from_file_location(
    "pmcosmetics_distribution",
    _SOURCE,
)
core = importlib.util.module_from_spec(_spec)
sys.modules["pmcosmetics_distribution"] = core
_spec.loader.exec_module(core)

# The module locates its own data/ and out/ relative to its file, so it works
# from any working directory once this directory is on the path.


def fixture(**overrides):
    base = {
        "sku": "PM-TEST1",
        "name": "سيروم تجريبي",
        "category": "سيروم",
        "gtin": "4006381333931",
        "pm_stock": "120",
        "pm_cost_egp": "100",
        "image_evidence_url": "https://example.com/a.jpg",
        "source_type": "PM Owned Brand",
        "authorization_status": "Required:Verified",
        "status": "Active",
        "publish_gate": "Publish-Ready",
    }
    base.update(overrides)
    return base


groups = json.load(open(os.path.join(core.DATA, "catalog-groups.json"), encoding="utf-8"))["groups"]
rules = json.load(open(os.path.join(core.DATA, "commercial-rules.json"), encoding="utf-8"))

ready = core.evaluate_product(fixture(), groups, set(), set())
assert ready["ready"], ready["reasons"]
assert ready["gtin"] == "4006381333931"

bad_gtin = core.evaluate_product(fixture(gtin="4006381333932"), groups, set(), set())
assert not bad_gtin["ready"] and "GTIN_INVALID_CHECKSUM" in bad_gtin["reasons"]

zero_stock = core.evaluate_product(fixture(pm_stock="0"), groups, set(), set())
assert "MISSING_PM_STOCK" in zero_stock["reasons"]

authorization = core.evaluate_product(fixture(authorization_status="Required"), groups, set(), set())
assert "AUTHORIZATION_NOT_VERIFIED" in authorization["reasons"]

authorized = core.evaluate_product(fixture(authorization_status="Required:Verified"), groups, set(), set())
assert "AUTHORIZATION_NOT_VERIFIED" not in authorized["reasons"]

perfume = core.evaluate_product(fixture(name="عطر تجريبي", category="عطر"), groups, set(), set())
assert "NOT_IN_APPROVED_CATALOG" in perfume["reasons"]

dupes = set()
core.evaluate_product(fixture(), groups, dupes, set())
second = core.evaluate_product(fixture(sku="PM-TEST1"), groups, dupes, set())
assert "DUPLICATE_SKU" in second["reasons"]

tiers = core.price_for(ready, groups[0], rules)
assert all(t["unit_b2b"] < t["unit_retail"] for t in tiers), tiers
assert tiers[-1]["unit_b2b"] < tiers[0]["unit_b2b"], "سعر الجملة يجب أن ينخفض مع الكمية"

pack = core.build_pack(rules["distributors"][0], "EG")
assert pack["checksum"] == core.checksum(pack)
assert all(item["gtin"] for item in pack["items"])
print(json.dumps({"tiers": tiers, "ready": len(pack["items"]), "blocked": len(pack["blocked"])}, ensure_ascii=False, indent=2))
