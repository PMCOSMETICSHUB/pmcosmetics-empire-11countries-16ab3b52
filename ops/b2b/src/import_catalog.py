"""استبدال الكتالوج التجريبي بالتصدير الحقيقي.

الاستخدام: python src/import_catalog.py <path/to/export.csv|xlsx> [--keep-backup]
- يحفظ نسخة المصدر كما هي في data/source/ مع بصمة SHA-256.
- يحوّل أسماء الأعمدة الشائعة في Odoo / Shopify إلى أعمدة الحزمة.
- لا يخمّن شيئاً: أي صف ناقص الأدلة يبقى محجوباً بعد التوليد.
"""
import csv
import hashlib
import io
import json
import os
import shutil
import sys
import zipfile
from xml.etree import ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
SOURCE_DIR = os.path.join(DATA, "source")
TARGET = os.path.join(DATA, "products.csv")

ALIASES = {
    "sku": ["default_code", "sku", "variant sku", "internal reference", "رمز المنتج", "كود"],
    "name": ["name", "title", "product name", "اسم المنتج", "الاسم"],
    "category": ["category", "product category", "categ_id", "tags", "القسم"],
    "gtin": ["barcode", "gtin", "ean", "variant barcode", "الباركود"],
    "pm_stock": ["qty_available", "stock", "inventory", "variant inventory qty", "virtual_available", "المخزون"],
    "pm_cost_egp": ["standard_price", "cost", "cost price", "unit cost", "التكلفة"],
    "image_evidence_url": ["image_128", "image_url", "image src", "image", "صورة"],
    "source_type": ["source_type", "vendor", "brand", "المصدر"],
    "authorization_status": ["authorization_status", "authorization", "التفويض"],
    "status": ["status", "active", "state", "الحالة"],
    "publish_gate": ["publish_gate", "evidence_gate", "بوابة النشر"],
}
POLICY = json.load(open(os.path.join(DATA, "source-policy.json"), encoding="utf-8"))
REQUIRED = POLICY["required_columns"]


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def xlsx_rows(path):
    """قراءة xlsx بلا اعتماديات: أول ورقة فقط، القيم المحسوبة."""
    namespace = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with zipfile.ZipFile(path) as archive:
        shared = []
        if "xl/sharedStrings.xml" in archive.namelist():
            root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            for item in root.findall(f"{namespace}si"):
                shared.append("".join(node.text or "" for node in item.iter(f"{namespace}t")))
        sheet = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    table = []
    for row in sheet.iter(f"{namespace}row"):
        cells = {}
        for cell in row.findall(f"{namespace}c"):
            ref = cell.get("r", "")
            column = "".join(ch for ch in ref if ch.isalpha())
            value_node = cell.find(f"{namespace}v")
            value = value_node.text if value_node is not None else ""
            if cell.get("t") == "s" and value:
                value = shared[int(value)]
            cells[column] = value or ""
        table.append(cells)
    if not table:
        return []
    header = table[0]
    keys = sorted(header, key=lambda c: (len(c), c))
    names = [header[k].strip() for k in keys]
    return [dict(zip(names, [row.get(k, "") for k in keys])) for row in table[1:]]


def read_table(path):
    if path.lower().endswith((".xlsx", ".xlsm")):
        return xlsx_rows(path)
    raw = open(path, "rb").read()
    text = raw.decode("utf-8-sig", errors="replace")
    sample = text[:4096]
    delimiter = ","
    if sample.count(";") > sample.count(","):
        delimiter = ";"
    elif "\t" in sample and sample.count("\t") > sample.count(","):
        delimiter = "\t"
    return list(csv.DictReader(io.StringIO(text), delimiter=delimiter))


def map_columns(rows):
    if not rows:
        return [], []
    source_by_lower = {k.strip().lower(): k for k in rows[0].keys()}
    mapping, missing = {}, []
    for target, candidates in ALIASES.items():
        found = next((source_by_lower[c] for c in candidates if c in source_by_lower), None)
        if found:
            mapping[target] = found
        elif target in REQUIRED:
            missing.append(target)
    out = []
    for row in rows:
        out.append({target: (row.get(source) or "").strip() for target, source in mapping.items()})
    return out, missing


def main(argv):
    if len(argv) < 2:
        print(json.dumps({"error": "مرر path/to/export.csv أو .xlsx كوسيط أول"}, ensure_ascii=False))
        return 2
    path = argv[1]
    if not os.path.isfile(path):
        print(json.dumps({"error": f"الملف غير موجود: {path}"}, ensure_ascii=False))
        return 2
    os.makedirs(SOURCE_DIR, exist_ok=True)
    backup = os.path.join(SOURCE_DIR, os.path.basename(path))
    if os.path.abspath(path) != os.path.abspath(backup):
        shutil.copy2(path, backup)
    digest = sha256(backup)
    rows = read_table(backup)
    mapped, missing = map_columns(rows)
    report = {
        "source_file": os.path.basename(backup),
        "source_sha256": digest,
        "rows_read": len(rows),
        "rows_mapped": len(mapped),
        "missing_required_columns": missing,
        "status": "BLOCKED" if missing else "OK",
    }
    manifest_path = os.path.join(SOURCE_DIR, "source-manifest.json")
    manifest = json.load(open(manifest_path, encoding="utf-8")) if os.path.exists(manifest_path) else {"sources": []}
    manifest["sources"] = [s for s in manifest["sources"] if s.get("file") != report["source_file"]]
    manifest["sources"].append({"file": report["source_file"], "sha256": digest, "rows": len(rows)})
    manifest["approved_source"] = POLICY["approved_source"]
    with open(manifest_path, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)

    if missing:
        report["note"] = "لم يتم استبدال الكتالوج: أعمدة إلزامية ناقصة."
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1

    with open(TARGET, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=REQUIRED)
        writer.writeheader()
        for row in mapped:
            writer.writerow({key: row.get(key, "") for key in REQUIRED})
    report["catalog_written"] = TARGET
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
