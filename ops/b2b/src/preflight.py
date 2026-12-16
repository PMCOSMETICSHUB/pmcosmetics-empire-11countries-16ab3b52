"""فاحص جاهزية التشغيل: بوابات مغلقة افتراضياً + تحقق من المخرجات (بدون شبكة)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pmcosmetics_distribution as core  # noqa: E402

EXPECTED_OPEN_KEYS = ("COMMERCIAL_PUBLISH_GATE", "PRODUCT_EVIDENCE_GATE", "BATCH_COMMERCIAL_PUBLISH_GATE", "COMMERCIAL_CATALOG_LIVE")
UNSAFE_WRITES = ("POST", "PUT", "PATCH", "DELETE")


def gate_state(env=None):
    env = env if env is not None else os.environ
    state = {key: str(env.get(key, "CLOSED")).upper() for key in EXPECTED_OPEN_KEYS}
    state["COMMERCIAL_CATALOG_LIVE"] = str(env.get("COMMERCIAL_CATALOG_LIVE", "false")).lower()
    open_all = (
        state["COMMERCIAL_PUBLISH_GATE"] == "OPEN"
        and state["PRODUCT_EVIDENCE_GATE"] == "OPEN"
        and state["BATCH_COMMERCIAL_PUBLISH_GATE"] == "OPEN"
        and state["COMMERCIAL_CATALOG_LIVE"] == "true"
    )
    return {"state": state, "commercial_writes": "GATE_OPEN" if open_all else "LOCKED"}


def synthetic_probe():
    """الاتصال الخارجي معطّل هنا (لا شبكة)، لذلك نُبلّغ المسبب بدل تخمين حالة الإنتاج."""
    return {
        "probe": "not_run",
        "reason": "NO_NETWORK_EGRESS",
        "how_to_run": "python src/probe_remote.py (محليًا أو في GitHub Actions على فرع preflight/tests)",
    }


def output_checks():
    problems = []
    if not os.path.exists(os.path.join(core.DATA, "source", "source-manifest.json")):
        problems.append("REAL_CATALOG_NOT_IMPORTED: الكتالوج الحالي بيانات تجريبية — لم يُرفع تصدير Odoo/Shopify بعد")
    files = sorted(f for f in os.listdir(core.OUT) if f.endswith(".json") and f.endswith("-pack.json"))
    if not files:
        problems.append("لا توجد حزم مولّدة — شغّل src/run_all.py")
    for name in files:
        pack = json.load(open(os.path.join(core.OUT, name), encoding="utf-8"))
        if pack.get("checksum") != core.checksum(pack):
            problems.append(f"{name}: checksum غير مطابق")
        for item in pack["items"]:
            if not item["gtin"] or not core.normalize_gtin(item["gtin"]):
                problems.append(f"{name}: GTIN غير صالح في {item['sku']}")
            if item["stock"] <= 0:
                problems.append(f"{name}: مخزون صفر في {item['sku']}")
            for tier in item["tiers"]:
                if tier["unit_b2b"] >= tier["unit_retail"]:
                    problems.append(f"{name}: هامش غير صالح في {item['sku']}/{tier['tier']}")
    return problems


def main():
    rules = json.load(open(os.path.join(core.DATA, "commercial-rules.json"), encoding="utf-8"))
    report = {
        "gates": gate_state(),
        "rules_gates": rules["gates"],
        "probe": synthetic_probe(),
        "output_problems": output_checks(),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    hard = [p for p in report["output_problems"] if not p.startswith("REAL_CATALOG_NOT_IMPORTED")]
    if hard:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
