import json
import re
from pathlib import Path

def _approved_numbers() -> list[str]:
    """The approved numbers, read from the one file that owns them.

    This guard used to hardcode the single approved number and assert the
    policy list equalled it, so adding an owner-approved contact required
    editing the guard too — a rule written twice, which is exactly what drifts.
    The config is now the only place the list lives; the guard enforces the
    relationships that must hold whatever the list contains.
    """
    brand = json.loads(Path("config/brand-identity.json").read_text(encoding="utf-8"))
    approved = brand["policy"]["approvedNumbers"]
    assert isinstance(approved, list) and approved, "approvedNumbers must be a non-empty list"
    return approved


APPROVED_LIST = _approved_numbers()


def _master() -> tuple[str, str]:
    """The master number, read from the one file that owns it.

    This guard hardcoded the master as a literal, so the owner changing the
    number forced an edit to the guard as well — the rule written twice, which
    is how a guard starts certifying its own assumption. The config owns the
    number; the guard now enforces the relationships that must hold whatever it
    is, and the change is a one-line edit in config/brand-identity.json.
    """
    brand = json.loads(Path("config/brand-identity.json").read_text(encoding="utf-8"))
    master = brand["masterController"]
    local, intl = master["number"], master["international"]
    assert re.fullmatch(r"0\d{10}", local), f"masterController.number is not an Egyptian mobile: {local!r}"
    assert re.fullmatch(r"20\d{10}", intl), f"masterController.international is not a +20 form: {intl!r}"
    assert intl == "20" + local[1:], (
        f"masterController.international {intl} is not the +20 form of {local}"
    )
    return local, intl


APPROVED_LOCAL, APPROVED_INTL = _master()
APPROVED_EMAIL = "shukrypeter79@gmail.com"
brand = json.loads(Path("config/brand-identity.json").read_text(encoding="utf-8"))

approved = brand["policy"]["approvedNumbers"]
assert approved == APPROVED_LIST, approved
# The master controller must still come first and must still be in the list.
assert approved[0] == APPROVED_LOCAL, approved
assert len(set(approved)) == len(approved), f"duplicate in approvedNumbers: {approved}"
assert brand["policy"]["singleNumberEnforced"] is True
assert brand["policy"]["publicWhatsAppCtaNumber"] == APPROVED_LOCAL
assert brand["policy"]["primaryEmail"] == APPROVED_EMAIL

# The master controller block and phones.primary must describe the same number as
# policy.approvedNumbers[0], or the estate has two "master" answers again.
master = brand["masterController"]
assert master["number"] == APPROVED_LOCAL, (master["number"], APPROVED_LOCAL)
assert master["international"] == APPROVED_INTL
assert master["waLink"] == f"https://wa.me/{APPROVED_INTL}", master["waLink"]
assert master["callLink"] == f"tel:+{APPROVED_INTL}", master["callLink"]
assert master.get("aliasesFoldInto") == APPROVED_LOCAL, (
    f"aliasesFoldInto is {master.get('aliasesFoldInto')!r}, but the master is {APPROVED_LOCAL}"
)
assert master.get("catalogLink"), "masterController must declare a catalogLink"
assert master.get("controlsSurfaces"), "masterController must declare the surfaces it controls"

# Every approved number needs a declared role, or one of them is an unexplained
# route that nobody owns.
roles = brand["policy"].get("approvedNumberRoles") or {}
for number in approved:
    assert number in roles, f"approved number {number} has no declared role"

nums = brand["phones"]
assert "primary" in nums, "phones.primary is missing"
assert nums["primary"]["local"] == APPROVED_LOCAL
assert nums["primary"]["international"] == APPROVED_INTL
assert nums["primary"]["wa"] == f"https://wa.me/{APPROVED_INTL}"
assert set(nums["primary"].get("roles") or []) == {"calls", "whatsapp"}, (
    "the primary number must be declared for both calls and WhatsApp"
)

# Every other entry under phones must be an approved number that declares its
# roles explicitly, so nothing can be dialled or messaged by accident.
for slot, entry in nums.items():
    if slot == "primary":
        continue
    local = entry["local"]
    assert local in approved, f"phones.{slot} ({local}) is not an approved number"
    assert entry.get("roles"), f"phones.{slot} declares no roles"
    if entry.get("notCalls"):
        assert "calls" not in entry["roles"], f"phones.{slot} declares notCalls but lists calls"
    if entry.get("wa"):
        assert f"wa.me/{entry['international']}" in entry["wa"], (
            f"phones.{slot}.wa does not carry its own number"
        )

# The declared WhatsApp and call lists must agree with the entries above.
wa_list = brand["policy"].get("whatsappNumbers") or []
call_list = brand["policy"].get("callNumbers") or []
assert APPROVED_INTL in wa_list, "the master number is missing from whatsappNumbers"
for slot, entry in nums.items():
    if "whatsapp" in (entry.get("roles") or []):
        assert entry["international"] in wa_list, (
            f"phones.{slot} is a WhatsApp number but is not in policy.whatsappNumbers"
        )
    if "calls" in (entry.get("roles") or []):
        assert entry["international"] in call_list, (
            f"phones.{slot} takes calls but is not in policy.callNumbers"
        )
for number in wa_list:
    assert number not in (brand["policy"].get("retiredNumbers") or []), (
        f"{number} is declared for WhatsApp and also declared retired"
    )

# Every additional contact must be listed as approved, and its declared roles must
# agree with every link it carries.
#
# This used to assert `notWhatsApp is True` for all of them. That was a 2026-12-07
# shape of the policy, not the policy: when the owner made 01277981581 a WhatsApp
# contact on 2026-12-10, the guard failed on a number that was correct, and the
# fix a hurried reader would reach for is deleting the number. So the rule is now
# the relationship — a wa.me link requires a whatsapp role, and the absence of the
# role forbids one — which stays true whatever the owner decides.
for contact in brand.get("additionalContacts") or []:
    local = contact["local"]
    assert local in approved, f"additional contact {local} is not an approved number"
    assert local != APPROVED_LOCAL, "an additional contact cannot reuse the master number"
    roles = set(contact.get("roles") or [])
    assert roles, f"additional contact {local} declares no roles"
    if "whatsapp" in roles:
        assert contact.get("notWhatsApp") is not True, (
            f"additional contact {local} declares a whatsapp role and notWhatsApp"
        )
        assert contact["international"] in wa_list, (
            f"additional contact {local} is a WhatsApp number but is not in policy.whatsappNumbers"
        )
    if "calls" in roles:
        assert contact["international"] in call_list, (
            f"additional contact {local} takes calls but is not in policy.callNumbers"
        )
    # Only an actual link is a route, and it may only exist for a declared role.
    for key, value in contact.items():
        if isinstance(value, str) and re.search(r"wa\.me/\d", value):
            assert "whatsapp" in roles, (
                f"additional contact {local} carries a wa.me route in {key} without a whatsapp role"
            )
            assert contact.get("notWhatsApp") is not True, (
                f"additional contact {local} carries a wa.me route in {key} but declares notWhatsApp"
            )
    # The master never stops being the routing number.
    assert contact.get("notOrdersOrInvoices", True) is True, (
        f"additional contact {local} may not carry order or invoice routes"
    )
print("additional contacts:", [c["local"] for c in brand.get("additionalContacts") or []])

for legacy, target in brand["numberAliases"].items():
    if legacy.startswith("_"):
        continue
    assert target == APPROVED_LOCAL, (legacy, target)
    assert re.fullmatch(r"0\d{10}", legacy), f"alias key is not an Egyptian mobile: {legacy!r}"
    # An alias may still be an approved contact: it stays live and reachable while
    # folding into the master for routing. It may never fold into itself.
    assert legacy != target, f"alias {legacy} folds into itself"

# The catalog link may point at any declared WhatsApp number, but it must point
# at one of them. Asserting it equals the master made the catalog number
# impossible to change without editing this guard, which is the rule being
# written twice.
catalog = brand["whatsappCatalog"]
match = re.search(r"wa\.me/(\d+)", catalog or "")
assert match, f"whatsappCatalog is not a wa.me link: {catalog!r}"
assert match.group(1) in wa_list, (
    f"whatsappCatalog points at {match.group(1)}, which is not in policy.whatsappNumbers {wa_list}"
)

print(f"catalog WhatsApp : {catalog} -> {match.group(1)}")
print("brand-identity single-number policy OK:", APPROVED_LOCAL, APPROVED_EMAIL)
