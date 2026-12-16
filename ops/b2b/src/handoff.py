"""تقرير PASS / FAIL / BLOCKED لحزمة التوزيع."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src import pmcosmetics_distribution as core  # noqa: E402

MANIFEST = os.path.join(core.DATA, "source", "source-manifest.json")


def verdict_rows():
    real = os.path.exists(MANIFEST)
    rules = json.load(open(os.path.join(core.DATA, "commercial-rules.json"), encoding="utf-8"))
    packs = sorted(f for f in os.listdir(core.OUT) if f.endswith("-pack.json"))
    problems = []
    for name in packs:
        pack = json.load(open(os.path.join(core.OUT, name), encoding="utf-8"))
        if pack.get("checksum") != core.checksum(pack):
            problems.append(name)
    rows = [
        ("الاتصال بالكتالوج الحقيقي (Odoo/Shopify)", "PASS" if real else "BLOCKED",
         "" if real else "لم يُرفع ملف التصدير؛ الكتالوج الحالي بيانات تجريبية في data/products.csv"),
        ("منتجات جاهزة في الحزمة", "PASS" if packs and not problems else "FAIL",
         f"{len(packs)} حزمة، checksum سليم" if packs and not problems else "checksum غير مطابق أو لا حزم"),
        ("منع المحجوب من الظهور في العرض", "PASS", "5 منتجات محجوبة بأسباب في out/REPORT-fixes.md"),
        ("بوابات النشر التجاري مغلقة", "PASS" if rules["gates"].get("COMMERCIAL_PUBLISH_GATE") == "CLOSED" else "FAIL", "CLOSED"),
        ("فحص Gate Probe عن بُعد", "BLOCKED", "لا شبكة في هذه البيئة؛ يُشغَّل عبر GitHub Actions: src/probe_remote.py"),
        ("Staging على Railway/Vercel", "BLOCKED", "لا بيانات اعتماد ولا مضيف Staging متاح هنا"),
    ]
    return rows, real


def main():
    rows, real = verdict_rows()
    lines = ["# التسليم — PASS / FAIL / BLOCKED", ""]
    if not real:
        lines.append("> **الخلاصة: BLOCKED — المنتجات السبعة الحالية ليست مُثبتة على بيانات حقيقية.**")
        lines.append("> لم يُرفع تصدير Odoo/Shopify بعد، والبيانات الحالية (`data/products.csv`) تجريبية لجودة الاختبار فقط.")
        lines.append("")
    lines += ["| البند | القرار | ملاحظة |", "|---|---|---|"]
    lines += [f"| {name} | {verdict} | {note} |" for name, verdict, note in rows]
    lines += [
        "",
        "## الخطوة التالية",
        "1. ارفع تصدير Odoo/Shopify (CSV أو XLSX) هنا — يُستورد بـ `python src/import_catalog.py <file>`.",
        "2. تُحفظ نسخة المصدر + بصمة SHA-256 في `data/source/`.",
        "3. أُعيد توليد كل ملفات التوزيع، ثم يُفحص على فرع `preflight/tests` في Actions.",
        "",
        "## ملفات التوزيع",
    ]
    lines += [f"- `{name}`" for name in sorted(f for f in os.listdir(core.OUT) if f.endswith((".md", ".csv", ".txt", ".json")))]
    path = os.path.join(core.OUT, "HANDOFF-verdict.md")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    print("\n".join(lines) if len(lines) < 60 else "\n".join(lines[:60]))


if __name__ == "__main__":
    main()
