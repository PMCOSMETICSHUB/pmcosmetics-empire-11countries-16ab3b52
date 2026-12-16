"""توليد حزم التوزيع لكل موزع معتمد + تقرير تفصيلي للأخطاء والإصلاحات."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pmcosmetics_distribution as core  # noqa: E402


def main():
    rules = json.load(open(os.path.join(core.DATA, "commercial-rules.json"), encoding="utf-8"))
    results = []
    for distributor in rules["distributors"]:
        pack = core.build_pack(distributor, distributor.get("region", "EG"))
        results.append(core.write_pack(pack))

    report_lines = ["# تقرير الأخطاء والإصلاحات — حزم التوزيع الجماعي", ""]
    sample = core.build_pack(rules["distributors"][0], rules["distributors"][0].get("region", "EG"))
    if sample["blocked"]:
        report_lines.append("## منتجات محجوبة (لم تُنشر)")
        report_lines.append("| SKU | الأسباب |")
        report_lines.append("|---|---|")
        for row in sample["blocked"]:
            report_lines.append(f"| `{row['sku']}` | {', '.join(row['reasons'])} |")
    else:
        report_lines.append("## لا منتجات محجوبة في حزمة الموزع الأول")
    report_lines += ["", "## جاهزية القنوات", "", "| القناة | حد القناة | وحدات متاحة | جاهز |", "|---|---:|---:|---|"]
    for channel in sample["readiness"]["channels"]:
        report_lines.append(
            f"| {channel['channel']} | {channel['cap']} | {channel['units_available']} | {'نعم' if channel['ok'] else 'لا'} |"
        )
    report_lines += ["", f"بصمة الحزمة (checksum): `{sample['checksum']}`", ""]
    path = os.path.join(core.OUT, "REPORT-fixes.md")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(report_lines))
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
