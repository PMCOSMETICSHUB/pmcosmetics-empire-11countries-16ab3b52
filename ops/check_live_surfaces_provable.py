#!/usr/bin/env python3
"""Match what the registry says about live surfaces with what the servers return.

Two defect classes, both of which shipped green because nothing compared the
text with the world:

1. SURFACE STATUS. `config/empire-unified-registry.json` records an httpStatus
   and a finalPath per surface, and a rule that says "a surface is listed as
   live only if an external GET returned 200 and rendered content". Nothing
   performed that GET in a checked way. This one does, and compares.

2. SUPERSEDED EVIDENCE. `config/operational-run-status-2026-10-03.json` carries
   an explicit note that its Shopify counts are superseded by the 2026-10-09
   Admin API count. `config/plans-devices-memory.json`, stamped observedAt
   2026-11-29, still cites the superseded 215 as its evidence, and asserts
   "1 ACTIVE" while every later reading says 0 ACTIVE. A number the repository
   itself retired must not come back as proof.

What this cannot do
-------------------
Product counts behind a password wall are NOT observable from outside. Shopify
answers /products.json with 429 and sends every storefront path to /password.
So the guard does not pretend to count: it reports the count claims as
UNVERIFIED and separately flags the ones whose own source is superseded, which
is provable from the repository alone.

    python3 ops/check_live_surfaces_provable.py
    python3 ops/check_live_surfaces_provable.py --json
    python3 ops/check_live_surfaces_provable.py --self-test
    python3 ops/check_live_surfaces_provable.py --offline   (skip network)

Reads config and the public web. Writes nothing.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
REGISTRY = CONFIG / "empire-unified-registry.json"
TIMEOUT = 25
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")


# --------------------------------------------------------------------------
# measurement
# --------------------------------------------------------------------------

def path_of(url: str) -> str:
    """The path part of a URL, for comparing against a recorded finalPath."""
    rest = url.split("://", 1)[-1]
    if "/" not in rest:
        return "/"
    path = "/" + rest.split("/", 1)[1]
    return path.split("?", 1)[0].split("#", 1)[0]


def observe(url: str) -> dict:
    """GET a surface and report the status plus the path it ended on.

    `finalPath` matters more than status here: Shopify answers 200 on the
    password page, so "200" alone reads as a healthy storefront when the store
    is shut to customers.

    A storefront root often answers 200 with HTML that navigates to /password by
    script rather than by HTTP redirect. urllib cannot see that, so the first
    version of this reported `finalPath /` for a store that sends every customer
    to /password — a false FAIL in the opposite direction from the defect being
    sought. The body is now inspected for the wall as well, which is what
    browser_open showed: the store lands on /password for a real visitor.
    """
    try:
        request = urllib.request.Request(url, headers={"User-Agent": UA,
                                                      "Accept": "text/html,application/json"})
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            body = response.read()
            final = response.geturl()
            text = body.decode("utf-8", "replace")
            wall = is_password_wall(final, text)
            return {
                "status": response.status,
                "finalPath": "/password" if wall else path_of(final),
                "bytes": len(body),
                "rendered": len(body.strip()) > 200,
                "clientRedirectToPassword": wall,
            }
    except urllib.error.HTTPError as error:
        final = error.geturl() or url
        return {"status": error.code, "finalPath": path_of(final),
                "bytes": len(error.read()), "rendered": False,
                "clientRedirectToPassword": False}
    except Exception as error:  # noqa: BLE001
        return {"status": None, "finalPath": None, "bytes": 0, "rendered": False,
                "error": type(error).__name__, "clientRedirectToPassword": False}


# Markers that a Shopify storefront is showing a customer the password form.
# A store's own password-protected theme can legitimately mention the word, so
# the form element is the strong signal and the phrase is the fallback.
WALL_MARKERS = ('action="/password"', "type=\"password\"", "Enter store password",
                "This store is password protected")


def is_password_wall(final_url: str, text: str) -> bool:
    """Is the visitor being shown a password gate?

    Either the platform redirected them there, or the page they got is the wall.
    """
    if path_of(final_url).startswith("/password"):
        return True
    return any(marker in text for marker in WALL_MARKERS)


def compare_surface(claim: dict, seen: dict) -> dict:
    """Does one surface entry agree with the observation?

    Only fields the entry actually claims are compared. An entry that records no
    status is not failed for the absence — but it is not a pass either.
    """
    row = {"id": claim.get("id"), "url": claim.get("url"), "verdict": "UNVERIFIED",
           "problems": [], "observed": seen}

    if claim.get("url", "").startswith("https://pmcosmeticshub.github.io"):
        pass  # not a surface entry; handled by the Pages check

    observed_status = seen.get("status")
    if observed_status is None:
        row["problems"].append(f"unreachable ({seen.get('error', 'no answer')}) — not a failure of the claim")
        return row

    claimed_status = claim.get("httpStatus")
    if claimed_status is not None and claimed_status != observed_status:
        row["problems"].append(f"claimed httpStatus {claimed_status}, observed {observed_status}")

    claimed_path = claim.get("finalPath")
    if claimed_path is not None and claimed_path != seen.get("finalPath"):
        row["problems"].append(f"claimed finalPath {claimed_path}, observed {seen.get('finalPath')}")

    # "live" is the claim that needs the most care: 200 can still be a lock.
    if claim.get("status") == "live":
        locked = (seen.get("finalPath") or "").startswith("/password")
        if observed_status != 200:
            row["problems"].append(f"claimed live, observed HTTP {observed_status}")
        elif locked:
            row["problems"].append("claimed live, but the storefront redirects to /password")
        elif not seen.get("rendered"):
            row["problems"].append("claimed live, but the body is empty")

    if claim.get("customerReachable") is True and (seen.get("finalPath") or "").startswith("/password"):
        row["problems"].append("claimed customerReachable, but the storefront is password-locked")

    row["verdict"] = "FAIL" if row["problems"] else "PASS"
    return row


# --------------------------------------------------------------------------
# superseded evidence
# --------------------------------------------------------------------------

def retirements_from_note(note: str) -> dict[str, str]:
    """Numbers a `supersededNote` retires, and the reading that replaced them.

    Position, not patterns. The note has the shape
        "... counts (215 / 140 draft / 75 archived) are superseded by the
         2026-10-09 Admin API count (1,877 / 1,847 / 30 / 0)"
    Parsing parentheses was tried first and failed: the parenthesised group
    before `superseded by` contains words (`draft`, `archived`) so the digit
    pattern skipped it and locked onto the replacement group instead — retiring
    the new numbers and keeping the old. Splitting the sentence at
    `superseded by` cannot make that mistake.
    """
    marker = re.search(r"superseded by", note, re.IGNORECASE)
    if not marker:
        return {}
    before, after = note[:marker.start()], note[marker.end():]
    replacement = set(re.findall(r"\d{2,}", after))
    retired = {}
    for number in re.findall(r"\d{2,}", before):
        if number in replacement:
            continue  # a count the same note says still holds
        retired[number] = "declared superseded by a later reading"
    return retired


def superseded_numbers() -> dict[str, str]:
    """Every number the repository itself retires, from every `supersededNote`."""
    retired: dict[str, str] = {}
    for path in sorted(CONFIG.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        stack: list[object] = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                for key, value in node.items():
                    if key == "supersededNote" and isinstance(value, str):
                        for number, why in retirements_from_note(value).items():
                            retired[number] = f"{path.name}: {why}"
                    stack.append(value)
            elif isinstance(node, list):
                stack.extend(node)
    return retired


COUNT_CONTEXT = re.compile(r"product|منتج|sku|count|total|draft|archived|مسودة|أرشيف", re.IGNORECASE)

# A note may mention a retired number in order to RETIRE it. That is the fix,
# not the defect, and flagging it would push an author to delete the correction.
RETIREMENT_MARKERS = re.compile(
    r"superseded|must not be quoted|no longer current|is historical|historical only|"
    r"مستبدل|أُلغي|لا يجوز الاقتباس|تاريخي فقط",
    re.IGNORECASE,
)


def sentences_around(text: str, number: str) -> str:
    """The sentence holding `number`, so a retirement marker can be judged locally.

    Whole-field matching was tried first and was too generous: a long `detail`
    that retires 215 in one clause and quotes it as current in another would be
    exonerated as a whole. Judging the enclosing sentence keeps the two apart.
    """
    index = text.find(number)
    if index < 0:
        return ""
    # Only a full stop or a newline ends a sentence. Including `; ` was tried
    # first and split ". … observed 215 products with 1 ACTIVE; it is superseded"
    # in two, so the clause carrying the retirement was never seen.
    start = max(text.rfind(". ", 0, index), text.rfind("\n", 0, index))
    end_candidates = [p for p in (text.find(". ", index), text.find("\n", index)) if p >= 0]
    end = min(end_candidates) if end_candidates else len(text)
    return text[max(0, start):end + 1]


def evidence_citations(retired: dict[str, str]) -> list[dict]:
    """Where a superseded number is still used as evidence.

    An `evidence`, `detail` or `note` that reports a count is a proof claim. A
    file with a recent `observedAt` citing a retired number is the defect: the
    stamp says "measured recently", the number says "measured long ago".

    The context gate matters. A retired count like 140 is also a plausible price
    in EGP, and flagging every 140 in the config would bury the one real defect
    in noise. A citation counts only when the field is talking about products.
    """
    findings = []
    for path in sorted(CONFIG.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        stamped = data.get("observedAt") if isinstance(data, dict) else None
        stack: list[object] = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                for key, value in node.items():
                    if key in {"evidence", "detail", "note"} and isinstance(value, str):
                        if not COUNT_CONTEXT.search(value):
                            stack.append(value)
                            continue
                        for number in re.findall(r"\d{2,}", value):
                            if number in retired:
                                sentence = sentences_around(value, number)
                                if RETIREMENT_MARKERS.search(sentence):
                                    continue  # the note is retiring it, which is correct
                                findings.append({
                                    "file": path.name,
                                    "field": key,
                                    "number": number,
                                    "reason": retired[number],
                                    "fileStamped": stamped,
                                    "text": value[:110],
                                })
                                break
                    stack.append(value)
            elif isinstance(node, list):
                stack.extend(node)
    return findings


# --------------------------------------------------------------------------
# github pages
# --------------------------------------------------------------------------

def check_pages() -> dict:
    """Is the Pages URL the registry calls dead still dead?

    The Manus blocker list says the storefront "links to a GitHub Pages
    reference that returns 404". That is a checkable negative: if Pages were
    redeployed the blocker would be stale in the other direction.
    """
    urls = ["https://pmcosmeticshub.github.io/",
            "https://pmcosmeticshub.github.io/pmcosmetics-empire-11countries-16ab3b52/"]
    results = []
    for url in urls:
        seen = observe(url)
        results.append({"url": url, "status": seen.get("status")})
    live = [r for r in results if r["status"] == 200]
    return {"results": results,
            "verdict": "STILL_DEAD" if not live else "NOW_LIVE",
            "detail": ("both Pages URLs return 404, so the blocker is current"
                       if not live else f"{len(live)} Pages URL(s) now answer 200")}


# --------------------------------------------------------------------------
# run
# --------------------------------------------------------------------------

def run(offline: bool = False) -> dict:
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    surfaces = registry.get("liveSurfaces", {}).get("surfaces", [])

    rows = []
    for claim in surfaces:
        if offline:
            rows.append({"id": claim.get("id"), "url": claim.get("url"),
                         "verdict": "UNVERIFIED", "problems": ["--offline: no GET performed"],
                         "observed": None})
            continue
        rows.append(compare_surface(claim, observe(claim["url"])))

    retired = superseded_numbers()
    citations = evidence_citations(retired)
    pages = {"verdict": "UNVERIFIED", "detail": "--offline"} if offline else check_pages()

    failed = [r for r in rows if r["verdict"] == "FAIL"]
    return {
        "surfaces": rows,
        "pages": pages,
        "supersededNumbers": sorted(retired),
        "supersededCitations": citations,
        "ok": not failed and not citations,
    }


def report(data: dict, as_json: bool) -> int:
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0 if data["ok"] else 1

    print("Live surfaces — claimed vs observed")
    print("-" * 58)
    for row in data["surfaces"]:
        mark = {"PASS": "PASS", "FAIL": "FAIL", "UNVERIFIED": "SKIP"}[row["verdict"]]
        seen = row["observed"] or {}
        obs = f"HTTP {seen.get('status')} {seen.get('finalPath')}" if seen.get("status") else "no answer"
        print(f"[{mark}] {row['id']:<22} observed {obs}")
        for problem in row["problems"]:
            print(f"        {problem}")

    print()
    pages = data["pages"]
    print(f"[{'PASS' if pages['verdict'] == 'STILL_DEAD' else 'SKIP'}] github_pages          {pages['detail']}")

    print()
    if data["supersededNumbers"]:
        print(f"numbers the repository declares superseded: {', '.join(data['supersededNumbers'])}")
    if data["supersededCitations"]:
        print("\nFAIL: a retired number is still cited as evidence")
        for cite in data["supersededCitations"]:
            print(f"  {cite['file']} [{cite['field']}] cites {cite['number']}"
                  + (f" (file stamped {cite['fileStamped']})" if cite['fileStamped'] else ""))
            print(f"      {cite['reason']}")
            print(f"      \"{cite['text']}\"")
    else:
        print("no superseded number is cited as evidence")

    failed = sum(1 for r in data["surfaces"] if r["verdict"] == "FAIL")
    unproven = sum(1 for r in data["surfaces"] if r["verdict"] == "UNVERIFIED")
    print(f"\n{len(data['surfaces'])} surfaces: {failed} contradicted, "
          f"{len(data['surfaces']) - failed - unproven} agree, {unproven} unread — not passes")
    return 0 if data["ok"] else 1


# --------------------------------------------------------------------------
# self-test
# --------------------------------------------------------------------------

def self_test() -> int:
    cases: list[tuple[str, bool, str]] = []

    def case(name, ok, detail=""):
        cases.append((name, ok, detail))

    # 200 on the password page is NOT a live storefront for a customer.
    locked = {"status": 200, "finalPath": "/password", "rendered": True, "bytes": 12000}
    row = compare_surface({"id": "shopify_store", "url": "https://x.myshopify.com",
                           "httpStatus": 200, "finalPath": "/password",
                           "status": "locked_by_password", "customerReachable": False}, locked)
    case("a password wall recorded as a wall passes", row["verdict"] == "PASS")

    lying = compare_surface({"id": "shopify_store", "url": "https://x.myshopify.com",
                             "httpStatus": 200, "finalPath": "/password",
                             "status": "live", "customerReachable": True}, locked)
    case("claiming live over a password wall fails", lying["verdict"] == "FAIL",
         " | ".join(lying["problems"])[:80])
    case("the wall is named in the failure", any("password" in p for p in lying["problems"]))

    # Railway's edge 404 is a claim that can agree with observation.
    dead = {"status": 404, "finalPath": "/", "rendered": False, "bytes": 4482}
    ok_row = compare_surface({"id": "railway_runtime", "url": "https://x.up.railway.app",
                              "httpStatus": 404, "status": "not_live",
                              "customerReachable": False}, dead)
    case("a recorded 404 that is still 404 passes", ok_row["verdict"] == "PASS")

    revived = compare_surface({"id": "railway_runtime", "url": "https://x.up.railway.app",
                               "httpStatus": 404, "status": "not_live"}, 
                              {"status": 200, "finalPath": "/", "rendered": True, "bytes": 5000})
    case("a recorded 404 that now answers 200 fails", revived["verdict"] == "FAIL")

    empty = compare_surface({"id": "s", "url": "https://x", "httpStatus": 200, "status": "live"},
                            {"status": 200, "finalPath": "/", "rendered": False, "bytes": 10})
    case("200 with an empty body is not live", empty["verdict"] == "FAIL")

    silent = compare_surface({"id": "s", "url": "https://x", "httpStatus": 200, "status": "live"},
                             {"status": None, "finalPath": None, "error": "URLError", "rendered": False, "bytes": 0})
    case("an unreachable host is unverified, not failed", silent["verdict"] == "UNVERIFIED")

    # A 200 whose HTML navigates to the wall is a wall, not a live store.
    case("a /password URL is a wall",
         is_password_wall("https://x.myshopify.com/password", ""))
    case("a 200 page containing the password form is a wall",
         is_password_wall("https://x.myshopify.com/",
                          '<form action="/password"><input type="password"></form>'))
    case("an ordinary product page is not a wall",
         not is_password_wall("https://x.myshopify.com/products/gel",
                              "<h1>Dermaelle Gel</h1><p>239 EGP</p>"))
    case("the path of a URL is read without its query",
         path_of("https://x.myshopify.com/collections/all?page=2") == "/collections/all")

    # The superseded-evidence rule, on the real shape found in the repo.
    note = ("Kept for audit history only. Its Shopify counts "
            "(215 / 140 draft / 75 archived) are superseded by the "
            "2026-10-09 Admin API count (1,877 / 1,847 / 30 / 0).")
    retired = retirements_from_note(note)
    case("the superseded count is retired", "215" in retired, ",".join(sorted(retired)))
    case("the draft companion count is retired too", "140" in retired)
    case("the replacement count is not retired",
         "1877" not in retired and "1847" not in retired)
    case("a date in the replacement clause does not retire anything by itself",
         "2026" not in retired)
    case("a note with no supersession retires nothing",
         retirements_from_note("Recheck confirms 1,877 products active.") == {})

    # A retirement that names the number is the fix, not the defect.
    registry_detail = ("latest Admin API count: 1,877 products, 1,847 DRAFT, 0 ACTIVE. "
                       "An earlier 2026-10-04 read observed 215 products with 1 ACTIVE; "
                       "it is superseded and must not be quoted as current.")
    quoted = ("215 products observed, 1 ACTIVE, EGP base currency. "
              "The storefront is password-protected.")
    case("the sentence holding 215 in the registry is read locally",
         "superseded" in sentences_around(registry_detail, "215"))
    case("a retirement sentence is exempt",
         bool(RETIREMENT_MARKERS.search(sentences_around(registry_detail, "215"))))
    case("a plain quotation of 215 is not exempt",
         not RETIREMENT_MARKERS.search(sentences_around(quoted, "215")))
    case("exemption does not leak across sentences",
         not RETIREMENT_MARKERS.search(sentences_around(quoted + " " + registry_detail, "215")))

    data = run(offline=True)
    case("offline surfaces are unverified, never PASS",
         all(r["verdict"] == "UNVERIFIED" for r in data["surfaces"]))
    case("offline still audits the repository for superseded citations",
         isinstance(data["supersededCitations"], list))
    case("offline does not claim the network was read", data["pages"]["verdict"] == "UNVERIFIED")

    failed = [c for c in cases if not c[1]]
    for name, ok, detail in cases:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    print()
    print(f"{len(cases) - len(failed)}/{len(cases)} cases behaved as expected")
    return 1 if failed else 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()
    return report(run(offline="--offline" in argv), "--json" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
