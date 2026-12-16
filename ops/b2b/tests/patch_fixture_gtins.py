"""مرة واحدة: إصلاح أرقام GTIN في ملف البيانات التجريبي (check digit صحيح)."""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import src.pmcosmetics_distribution as core  # noqa: E402


def with_digit(base12):
    body = base12
    total = 0
    for i, ch in enumerate(reversed(body)):
        total += int(ch) * (3 if i % 2 == 0 else 1)
    return body + str((10 - total % 10) % 10)


def main():
    path = os.path.join(core.DATA, "products.csv")
    with open(path, newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
        fields = list(rows[0].keys())
    fixed = 0
    for row in rows:
        gtin = (row.get("gtin") or "").strip()
        if len(gtin) != 13 or core.normalize_gtin(gtin):
            continue
        row["gtin"] = with_digit(gtin[:12])
        fixed += 1
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print("fixed gtins:", fixed)


if __name__ == "__main__":
    main()
