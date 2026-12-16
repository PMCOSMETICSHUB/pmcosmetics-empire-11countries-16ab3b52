"""Driver-checked local preview: builds the page the app serves and verifies its numbers.

Runs on the device: no sockets, so it renders the same HTML the express dev server
(ops/local-preview.mjs) would return, and asserts the routing policy holds.

The policy is read from config/brand-identity.json, never retyped here. This file
used to assert singleNumberEnforced, exactly one approved number, and exactly one
wa.me CTA. When the owner added a catalog WhatsApp line and a calls-only contact,
the guard failed on three numbers that were all correct: it was testing a
2026-11-18 shape of the policy, not the policy. A guard that hardcodes the answer
cannot notice the answer changing on purpose.
"""
import json
from pathlib import Path

root = Path(__file__).resolve().parent.parent
brand = json.loads((root / "config/brand-identity.json").read_text(encoding="utf-8"))
policy = brand["policy"]

# The invariant that survives every owner decision: one master controller, and the
# policy that says so in writing.
assert policy["singleNumberEnforced"] is True, policy
master = brand["masterController"]["number"]
assert master in policy["approvedNumbers"], (master, policy["approvedNumbers"])
assert policy["approvedBy"] == "owner", policy["approvedBy"]

approved = [brand["phones"][k] for k in brand["phones"] if brand["phones"][k]]
additional = brand.get("additionalContacts") or []


def label(entry):
    return "0" + entry["international"].removeprefix("20")


labels = [label(p) for p in approved]
additional_labels = [label(a) for a in additional]

# Only a number whose role includes WhatsApp may become a wa.me route.
wa = {p["wa"] for p in approved if p.get("wa") and not p.get("notWhatsApp")}

# Every number the policy calls approved must be present, and nothing else may be.
assert sorted(labels + additional_labels) == sorted(policy["approvedNumbers"]), (
    sorted(labels + additional_labels), policy["approvedNumbers"])
assert master in labels, labels
# An additional contact may now carry WhatsApp — but only if its own entry says so.
# The old blanket "all notWhatsApp" was the 2026-12-07 policy, and asserting it
# would have failed a correct entry rather than a wrong one.
for a in additional:
    roles = set(a.get("roles") or (["calls"] if a.get("notWhatsApp") else ["calls", "whatsapp"]))
    if a.get("notWhatsApp") is True:
        assert "whatsapp" not in roles, a
    if "whatsapp" in roles:
        assert f"wa.me/{a['international']}" in (a.get("wa") or ""), a
assert brand["whatsappCatalog"] == brand["phones"]["catalog"]["wa"], brand["whatsappCatalog"]
assert policy["primaryEmail"] == brand["masterController"]["email"] == "shukrypeter79@gmail.com"
for retired in policy["retiredNumbers"]:
    assert brand["numberAliases"][retired] == master, retired

html = [
    "<!doctype html><html lang='ar' dir='rtl'><head><meta charset='utf-8'>"
    f"<title>{brand['brandName']}</title></head><body>"
    f"<h1>{brand['brandName']}</h1><p>{brand['tagline']}</p><div class='cards'>"
]
for i, p in enumerate(approved):
    tag = "كتالوج واتساب" if p.get("notCalls") else "الرقم المعتمد الوحيد"
    html.append(
        f"<a class='card{' primary' if i == 0 else ''}' href='{p['wa']}'>"
        f"<span class='num'>{label(p)}</span>"
        f"<span class='tag'>{tag}</span></a>"
    )
html.append(
    f"<a class='card' href='{brand['whatsappCatalog']}'>"
    f"<span class='num'>كتالوج واتساب</span>"
    f"<span class='tag'>{brand['whatsappCatalog']}</span></a>"
)
for a in additional:
    # Displayed and dialled; a WhatsApp route only when that contact declares one.
    roles = set(a.get("roles") or (["calls"] if a.get("notWhatsApp") else ["calls", "whatsapp"]))
    href = a["wa"] if "whatsapp" in roles and a.get("wa") else f"tel:+{a['international']}"
    tag = "للتواصل والاتصال وواتساب" if "whatsapp" in roles else "للتواصل والاتصال"
    html.append(
        f"<a class='card' href='{href}'>"
        f"<span class='num'>{label(a)}</span>"
        f"<span class='tag'>{tag}</span></a>"
    )
html.append(f"</div><small>local-dev preview · {policy['primaryEmail']}</small></body></html>")
page = "".join(html)

(Path(__file__).resolve().parent / "local-preview.html").write_text(page, encoding="utf-8")

for number in labels + additional_labels:
    assert number in page, number

# The one thing that must never happen: an additional contact becoming an ORDER
# route. It may now be reached on WhatsApp, so the assertion is no longer "no
# wa.me link for this number" — it is that the order CTA is still the master, and
# that no additional contact claims an order role.
for extra in additional_labels:
    assert extra in page, extra
for a in additional:
    if a.get("notOrdersOrInvoices", True) is not True:
        raise AssertionError(f"additional contact {a['local']} may carry order routes")
assert page.count(f"href='{brand['masterController']['waLink']}'") >= 1
assert f"href='{brand['masterController']['waLink']}'" in page
assert not any(r in page for r in policy["retiredNumbers"]), "retired number leaked into preview"

print("local preview OK")
print("master controller:", master)
print("numbers shown:", " / ".join(labels + additional_labels))
print("wa.me routes:", ", ".join(sorted(wa)))
print("retired numbers folded:", ", ".join(policy["retiredNumbers"]))
print("page chars:", len(page))
