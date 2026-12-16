import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src import pmcosmetics_distribution as core  # noqa: E402

path = os.path.join(core.DATA, "products.csv")
with open(path, newline="", encoding="utf-8-sig") as handle:
    rows = list(csv.DictReader(handle))
    fields = list(rows[0].keys())
changed = 0
for row in rows:
    if row.get("authorization_status", "").strip() == "Not Required":
        row["authorization_status"] = "Required:Verified"
        changed += 1
with open(path, "w", newline="", encoding="utf-8") as handle:
    writer = csv.DictWriter(handle, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
print("changed:", changed)
print(core.normalize_gtin(rows[0]["gtin"]), rows[0]["authorization_status"])
