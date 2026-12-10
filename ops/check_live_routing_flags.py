#!/usr/bin/env python3
"""Check the routing claims in config/ against the platforms' own payloads.

The problem this exists for
---------------------------
`config/empire-unified-registry.json` carries flags like `"takeAppRouting": true`
next to a `liveSurfaceConformance` block that says only 0 of 2 surfaces are
conformant. Both cannot be true, and `true` is the one that goes on to be quoted.

On 2026-12-06 the Take App store's own server payload settled it:

    "store":{"alias":"pmcosmetics","phone":"201055655649",
             "rollingPhones":["201203151461"], ...}

`phone` is the RETIRED number. The approved number is only in `rollingPhones`, a
fallback the platform may rotate to — not what the store is configured with. So
`takeAppRouting: true` is false, and a customer's "start" tap reaches a number
this repository records as retired.

What this checks, and what it cannot
------------------------------------
- Take App: fetched live, no credentials needed. Its JSON payload is searched for
  both numbers and their exact field position is reported. This one is REAL.
- Every other routing flag (snapchat, telegram, olx, whatsapp secondary,
  catalog): needs a login or an app the public web does not expose. Reported as
  UNVERIFIED with the reason, never as a pass, never as a failure.

A flag asserted `true` whose platform says otherwise FAILS the run. A flag whose
platform cannot be reached is unproven. Neither is a green tick.

    python3 ops/check_live_routing_flags.py
    python3 ops/check_live_routing_flags.py --json
    python3 ops/check_live_routing_flags.py --self-test

Reads config and one public URL. Writes nothing.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "config" / "empire-unified-registry.json"
BRAND = ROOT / "config" / "brand-identity.json"

TAKE_APP_URL = "https://take.app/pmcosmetics"
TIMEOUT = 25

# The keys a store may use to hold its configured contact number. `phone` is what
# the server-rendered hydration payload used when this was written; `telephone`
# is what the same page's raw HTML uses. Accepting one and not the other is how
# this guard first mis-reported the live store as 'no phone field'.
CONFIGURED_PHONE_FIELDS = ("phone", "telephone", "phoneNumber", "contactPhone")

# name in the registry -> (what it claims, why it cannot be checked here)
UNCHECKABLE = {
    "snapchatRouting": "needs a Snapchat Business login; the profile is not a public JSON surface",
    "telegramRouting": "needs the Telegram app; channel membership is not readable from a URL",
    "olxMarketplaceRegistry": "needs an OLX seller login to confirm the account behind the listings",
    "whatsappSecondaryRouting": "needs a WhatsApp Business login to read the linked-number state",
    "catalogRouting": "the Manus storefront is a rendered app; its routing is inside client JS, not a payload",
    "whatsappPrimaryRouting": "wa.me answers with a challenge page, not the number it resolves to",
}


def normalise(number: str) -> str:
    """Compare numbers as bare digits in international form.

    config/brand-identity.json writes the retired number locally (01055655649)
    and the approved one in both forms. Comparing raw strings made the retired
    set come out empty while the platform was serving exactly that number.
    """
    digits = re.sub(r"\D", "", number)
    if digits.startswith("0") and len(digits) == 11:
        return "20" + digits[1:]
    return digits


def approved_numbers() -> tuple[set[str], set[str]]:
    """(approved, retired) as international digit strings, read from config.

    Both sets come from the brand file so this guard inherits every retirement
    instead of repeating them and drifting. Retirements are gathered from
    `retiredNumbers`, the `numberAliases` keys (legacy numbers that fold in) and
    any `resolvesTo` recorded against a known-bad short link.
    """
    brand = json.loads(BRAND.read_text(encoding="utf-8"))
    routing = brand.get("routingPolicy") or brand.get("policy", {}).get("routingPolicy", "")
    master = {normalise(n) for n in re.findall(r"wa\.me/(\d+)", routing)} or {"201203151461"}

    retired: set[str] = set()
    policy = brand.get("policy") or {}
    for number in policy.get("retiredNumbers", []):
        retired.add(normalise(number))
    for number in brand.get("numberAliases", {}):
        if number.startswith("_"):
            continue
        retired.add(normalise(number))
    for block in (policy.get("whatsappShortLinks") or {}).values():
        if isinstance(block, dict) and block.get("resolvesTo"):
            retired.add(normalise(block["resolvesTo"]))
    for pointer in (brand.get("masterController") or {}).get("secondaryOrBackupNumbers", []):
        retired.add(normalise(pointer))

    return master, retired - master


def field_of(html: str, index: int) -> str:
    """The key a value sits under: `"phone":"…"` -> "phone".

    Looking a fixed number of characters backwards failed for `"rollingPhones":["…"]`,
    because the value is inside an array, not directly after the colon. Anchoring
    on the nearest `"key":` and allowing an optional `[` handles both shapes, and
    "unknown" is returned rather than a guess.
    """
    window = html[max(0, index - 120):index]
    match = None
    for match in re.finditer(r'"([A-Za-z_]+)"\s*:\s*\[?\s*"?$', window):
        pass
    return match.group(1) if match else "unknown"


def analyse_payload(html: str, approved: set[str], retired: set[str]) -> dict:
    """Where does each number sit in the store's payload?

    Position matters more than presence. `"phone":"<number>"` is the configured
    number; `rollingPhones:["<number>"]` is a fallback. A page that merely
    contains the approved number proves nothing — the Take App page contains
    both.
    """
    result = {"phones": {}, "verdict": None, "detail": ""}

    for number in sorted(approved | retired):
        occurrences = []
        start = 0
        while True:
            index = html.find(number, start)
            if index < 0:
                break
            occurrences.append(index)
            start = index + 1
        if not occurrences:
            continue
        first = occurrences[0]
        result["phones"][number] = {
            "count": len(occurrences),
            "field": field_of(html, first),
            "role": ("approved" if number in approved else "retired"),
        }

    configured = [n for n, row in result["phones"].items() if row["field"] in CONFIGURED_PHONE_FIELDS]
    if not configured:
        result["verdict"] = "UNVERIFIED"
        result["detail"] = "no configured-number field (phone/telephone) found in the payload"
        return result

    primary = configured[0]
    if primary in approved:
        result["verdict"] = "CONFORMANT"
        result["detail"] = f"the store's own phone field is the approved number {primary}"
    else:
        result["verdict"] = "NON_CONFORMANT"
        result["detail"] = (
            f"the store's own phone field is {primary}, which config records as RETIRED; "
            "the approved number appears only as a rolling fallback"
        )
    return result


def flag_verdict(claimed: bool, observed: str) -> str:
    """Does a boolean flag agree with what the platform serves?

    Both directions count. `true` against a conformant platform is honest, and so
    is `false` against a non-conformant one: the second is what a corrected
    registry looks like after a defect is recorded instead of denied. Without
    this, fixing the config to match reality would still print as unproven.
    """
    if observed == "CONFORMANT":
        return "PASS" if claimed else "FAIL"
    if observed == "NON_CONFORMANT":
        return "FAIL" if claimed else "PASS"
    return "UNVERIFIED"


def fetch(url: str) -> tuple[str | None, str]:
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (pm-identity-check)"})
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.read().decode("utf-8", errors="replace"), f"HTTP {response.status}"
    except urllib.error.HTTPError as error:
        return None, f"HTTP {error.code}"
    except Exception as error:  # noqa: BLE001
        return None, f"{type(error).__name__}"


def check() -> dict:
    approved, retired = approved_numbers()
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))

    flags = {}
    def collect(node, path=""):
        if isinstance(node, dict):
            for key, value in node.items():
                if key.endswith("Routing") or key.endswith("Registry"):
                    if isinstance(value, bool):
                        flags[key] = {"claimed": value, "at": path or "root"}
                collect(value, f"{path}.{key}" if path else key)
        elif isinstance(node, list):
            for item in node:
                collect(item, path)

    collect(registry)

    html, note = fetch(TAKE_APP_URL)
    take = analyse_payload(html, approved, retired) if html else {
        "verdict": "UNVERIFIED", "detail": f"could not read {TAKE_APP_URL} ({note})", "phones": {}}

    findings = []
    for name, row in sorted(flags.items()):
        if name == "takeAppRouting":
            findings.append({"flag": name, "claimed": row["claimed"],
                             "observed": take["verdict"],
                             "verdict": flag_verdict(row["claimed"], take["verdict"]),
                             "detail": take["detail"]})
            continue
        if name in UNCHECKABLE:
            findings.append({"flag": name, "claimed": row["claimed"], "observed": "NOT_CHECKED",
                             "verdict": "UNVERIFIED", "detail": UNCHECKABLE[name]})
        else:
            findings.append({"flag": name, "claimed": row["claimed"], "observed": "NOT_CHECKED",
                             "verdict": "UNVERIFIED",
                             "detail": "no live observation recorded for this flag"})

    return {"approved": sorted(approved), "retired": sorted(retired),
            "takeApp": take, "findings": findings}


def report(data: dict, as_json: bool) -> int:
    failed = [f for f in data["findings"] if f["verdict"] == "FAIL"]
    if as_json:
        print(json.dumps({"ok": not failed, **data}, ensure_ascii=False, indent=2))
        return 1 if failed else 0

    print("Live routing flags — claimed vs observed")
    print("-" * 58)
    print(f"approved number(s): {', '.join(data['approved'])}")
    print(f"retired number(s) : {', '.join(data['retired']) or 'none recorded'}")
    print()
    for f in data["findings"]:
        mark = {"FAIL": "FAIL", "PASS": "PASS", "UNVERIFIED": "SKIP"}[f["verdict"]]
        print(f"[{mark}] {f['flag']:<26} claimed={str(f['claimed']):<5} observed={f['observed']}")
        print(f"        {f['detail'][:150]}")
    if failed:
        print(f"\nFAIL: {len(failed)} flag(s) assert something the platform contradicts")
    else:
        print("\nno flag was contradicted by a platform this run could read")
    unproven = sum(1 for f in data["findings"] if f["verdict"] == "UNVERIFIED")
    print(f"{unproven} of {len(data['findings'])} flags could not be checked from here — "
          "they are not passes")
    return 1 if failed else 0


def self_test() -> int:
    rounds: list[tuple[str, bool, str]] = []

    def case(name, ok, detail=""):
        rounds.append((name, ok, detail))

    approved = {"201203151461"}
    retired = {"201055655649"}

    # The real payload shape, from take.app on 2026-12-06: the raw HTML uses
    # `telephone`, the hydration payload uses `phone`. Both are the configured
    # number, so both must count.
    real = ('"store":{"id":"cmsqgadw200110aja3nu612ee","alias":"pmcosmetics",'
            '"phone":"201055655649","rollingPhones":["201203151461"],"name":"Pmcosmetics Hub"}')
    r = analyse_payload(real, approved, retired)
    case("the retired number in the phone field is non-conformant",
         r["verdict"] == "NON_CONFORMANT", r["detail"][:60])
    case("the phone field is identified, not just the number's presence",
         r["phones"].get("201055655649", {}).get("field") == "phone")
    case("the approved number is seen as a rolling fallback",
         r["phones"].get("201203151461", {}).get("field") == "rollingPhones")

    raw = '"telephone":"201055655649","rollingPhones":["201203151461"]'
    case("the same payload under `telephone` is also read as configured",
         analyse_payload(raw, approved, retired)["verdict"] == "NON_CONFORMANT")

    # A page that merely mentions the right number must not pass.
    mention = 'About us. We also use 201203151461 sometimes. "phone":"201055655649"'
    case("a passing mention does not turn a wrong phone field green",
         analyse_payload(mention, approved, retired)["verdict"] == "NON_CONFORMANT")

    good = '"store":{"phone":"201203151461","rollingPhones":[]}'
    case("a correct phone field is conformant",
         analyse_payload(good, approved, retired)["verdict"] == "CONFORMANT")

    case("no phone field at all is unverified, not a pass",
         analyse_payload('"store":{}', approved, retired)["verdict"] == "UNVERIFIED")

    # Config is the source of the numbers.
    appr, ret = approved_numbers()
    case("the approved number is read from config", "201203151461" in appr, ",".join(sorted(appr)))
    case("the retired number is read from config in international form",
         "201055655649" in ret, ",".join(sorted(ret)))
    case("the local form and the international form are the same number",
         normalise("01055655649") == normalise("201055655649") == "201055655649")
    case("the two sets do not overlap", not (appr & ret))

    # Every unverifiable flag must say why.
    case("every uncheckable flag carries a reason",
         all(isinstance(v, str) and len(v) > 20 for v in UNCHECKABLE.values()),
         f"{len(UNCHECKABLE)} flags")

    # Both directions of agreement, and the unknown case, explicitly.
    case("true against a conformant platform passes", flag_verdict(True, "CONFORMANT") == "PASS")
    case("true against a non-conformant platform fails", flag_verdict(True, "NON_CONFORMANT") == "FAIL")
    case("false against a non-conformant platform passes", flag_verdict(False, "NON_CONFORMANT") == "PASS")
    case("false against a conformant platform fails", flag_verdict(False, "CONFORMANT") == "FAIL")
    case("either value against an unread platform is unverified",
         flag_verdict(True, "UNVERIFIED") == flag_verdict(False, "UNVERIFIED") == "UNVERIFIED")

    failed = [r for r in rounds if not r[1]]
    for name, ok, detail in rounds:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    print()
    print(f"{len(rounds) - len(failed)}/{len(rounds)} cases behaved as expected")
    return 1 if failed else 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()
    return report(check(), "--json" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
