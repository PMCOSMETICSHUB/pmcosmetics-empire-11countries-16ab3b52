#!/usr/bin/env python3
"""Can a search engine find the 16 products? Measure it, do not assume it.

Why this exists
---------------
The repository spent real effort on search: structured data per product, a
sitemap plan, a "turn to visitors" next step. None of it can work if the pages
say `noindex`, and nobody had checked. Reading one product page showed:

    <meta name="robots" content="noindex">

on a product page whose JSON-LD otherwise describes it perfectly — name, price
1799 EGP, InStock, seller. Perfect markup that no crawler is allowed to keep.

So this guard asks the only question that matters and answers it from the page:
is each live product discoverable? It also reports the two things that make a
listing weak even when it is indexed — a product image that is the category
image, and a store timezone that is not the market's.

    python3 ops/check_storefront_discoverable.py
    python3 ops/check_storefront_discoverable.py --json
    python3 ops/check_storefront_discoverable.py --self-test
    python3 ops/check_storefront_discoverable.py --offline   (read config only)

Reads the public web. Writes nothing. Changes nothing on any platform: being
`noindex` is a platform setting on the owner's store, and this tool cannot and
will not flip it.

Exit codes: 0 every product discoverable, 1 at least one is not, 2 unmeasured.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STOREFRONT = "https://take.app/pmcosmetics"
TIMEOUT = 25
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")

# The market this store sells into. A store whose organisation timezone is not
# this one reports its opening hours and its day boundaries in another country.
EXPECTED_TIMEZONE = "Africa/Cairo"


def fetch(url: str) -> str | None:
    """GET a page and return its HTML, or None when it cannot be read."""
    try:
        request = urllib.request.Request(
            url, headers={"User-Agent": UA, "Accept": "text/html"})
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.read().decode("utf-8", "replace") if error.code == 200 else None
    except Exception:  # noqa: BLE001
        return None


def product_ids(html: str) -> list[str]:
    """Distinct product ids on a page, in first-seen order.

    A product rendered twice (list + card) is one product. Duplicates here would
    inflate the count and then fail every per-page check that follows.
    """
    seen: list[str] = []
    for match in re.findall(r"take\.app/pmcosmetics/p/([a-z0-9]+)", html):
        if match not in seen:
            seen.append(match)
    return seen


def robots_directive(html: str) -> str:
    """The page's robots meta content, lowercased, or 'absent'."""
    match = re.search(r'<meta\s+name="robots"\s+content="([^"]*)"', html, re.I)
    return match.group(1).strip().lower() if match else "absent"


def is_noindex(html: str) -> bool:
    """Is this page forbidden from being indexed?

    `noindex` wins over every other token on the line, so `noindex,follow` is a
    noindex. `index,follow` is not. The absence of the tag is not a noindex —
    that is the correct SEO default and must not be reported as a failure.
    """
    directive = robots_directive(html)
    return "noindex" in directive or "none" in directive.split(",")


def first_media_url(html: str) -> str | None:
    """The first product media URL, from the embedded product object."""
    match = re.search(r'"medias"\s*:\s*\[\s*\{[^}]*?"url"\s*:\s*"([^"]+)"', html, re.S)
    if match:
        return match.group(1)
    match = re.search(r'"image"\s*:\s*\[\s*"([^"]+)"', html)
    return match.group(1) if match else None


def timezone_of(html: str) -> str | None:
    """The organisation timezone, whether escaped or plain.

    Take App ships it inside Next.js's streamed payload, where the quotes are
    backslash-escaped, so a plain `"timezone":"X"` pattern matches nothing and
    the field reads as absent. Reading it as absent would have hidden a real
    violation, so both encodings are accepted.
    """
    for pattern in (r'"timezone"\s*:\s*"([^"]+)"',
                    r'\\"timezone\\"\s*:\s*\\"([^\\"]+)\\"'):
        match = re.search(pattern, html)
        if match:
            return match.group(1)
    return None


def category_images(html: str) -> set[str]:
    """Media URLs the storefront uses for categories.

    The category tiles and the category card carry the picture that stands for
    the whole category. A product whose own media is one of these is showing a
    category icon to the customer instead of its own bottle, which is a defect
    a per-page crawl cannot see: every page is internally consistent.

    The window must reach from the category link to its picture, and the picture
    can sit ~900 characters in (the card wraps the image in several divs). So
    the window runs to whichever comes first — the next product link, or the
    link's own `</a>` — bounded so it can never swallow a neighbouring card.
    """
    urls: set[str] = set()
    for match in re.finditer(r'href="[^"]*/c/[a-z0-9]+"', html):
        rest = html[match.start():match.start() + 2000]
        cuts = [index for index in (rest.find("/p/"), rest.find("</a>")) if index != -1]
        window = rest[:min(cuts)] if cuts else rest
        for url in re.findall(
                r'cdn3\.take\.app/media/([A-Za-z0-9]+\.(?:jpg|jpeg|png|webp))', window):
            urls.add(url)
    return urls


def structured_data(html: str) -> dict:
    """What the Product JSON-LD says, so the report quotes the page, not us."""
    out: dict = {"type": None, "price": None, "currency": None, "availability": None}
    match = re.search(r'"@type"\s*:\s*"Product"(.{0,1200})', html, re.S)
    if not match:
        return out
    block = match.group(1)
    out["type"] = "Product"
    price = re.search(r'"price"\s*:\s*([0-9.]+)', block)
    if price:
        out["price"] = float(price.group(1))
    currency = re.search(r'"priceCurrency"\s*:\s*"([A-Z]{3})"', block)
    if currency:
        out["currency"] = currency.group(1)
    availability = re.search(r'"availability"\s*:\s*"[^"]*/([A-Za-z]+)"', block)
    if availability:
        out["availability"] = availability.group(1)
    return out


def check(storefront_html: str, page_htmls: dict[str, str | None]) -> dict:
    """Judge a storefront from the pages supplied. No network, no guessing.

    Split out from the fetch so `--self-test` can drive it with known HTML.
    """
    ids = product_ids(storefront_html)
    category_timezone = timezone_of(storefront_html)
    category_media = category_images(storefront_html)
    rows = []
    for product_id in ids:
        html = page_htmls.get(product_id)
        if html is None:
            rows.append({"id": product_id, "measured": False,
                         "reason": "page not readable"})
            continue
        data = structured_data(html)
        media = first_media_url(html)
        media_name = media.rsplit("/", 1)[-1].split("?", 1)[0] if media else None
        rows.append({
            "id": product_id,
            "measured": True,
            "noindex": is_noindex(html),
            "robots": robots_directive(html),
            "media": media,
            "showsCategoryImage": bool(media_name and media_name in category_media),
            "structured": data,
            "hasStructuredData": data["type"] == "Product",
            "hasPrice": data["price"] is not None,
        })
    measured = [row for row in rows if row.get("measured")]
    indexable = [row for row in measured if not row["noindex"]]
    media = [row["media"] for row in measured if row.get("media")]
    duplicated_media = sorted({url for url in media if media.count(url) > 1})
    wrong_picture = [row["id"] for row in measured if row.get("showsCategoryImage")]
    return {
        "storefrontProducts": len(ids),
        "pagesMeasured": len(measured),
        "pagesUnreadable": len(rows) - len(measured),
        "indexable": len(indexable),
        "noindex": len(measured) - len(indexable),
        "withStructuredData": sum(1 for row in measured if row["hasStructuredData"]),
        "withPrice": sum(1 for row in measured if row["hasPrice"]),
        "sharedImages": duplicated_media,
        "productsShowingCategoryImage": wrong_picture,
        "timezone": category_timezone,
        "timezoneCorrect": category_timezone == EXPECTED_TIMEZONE,
        "rows": rows,
    }


def report(result: dict) -> int:
    print("storefront discoverability — measured, not assumed")
    print("-" * 66)
    if result["storefrontProducts"] == 0:
        print("UNMEASURED: the storefront returned no product links.")
        return 2
    print(f"products on the storefront : {result['storefrontProducts']}")
    print(f"product pages read         : {result['pagesMeasured']}")
    print(f"allowed to be indexed      : {result['indexable']}")
    print(f"blocked by noindex         : {result['noindex']}")
    print(f"carry Product JSON-LD      : {result['withStructuredData']}")
    print(f"carry a price in schema    : {result['withPrice']}")
    print(f"store timezone             : {result['timezone']} "
          f"({'expected' if result['timezoneCorrect'] else 'NOT ' + EXPECTED_TIMEZONE})")
    if result["sharedImages"]:
        print(f"image URL used by >1 product: {len(result['sharedImages'])}")
        for url in result["sharedImages"]:
            print(f"    {url}")
    if result.get("productsShowingCategoryImage"):
        print(f"products showing the CATEGORY image instead of their own: "
              f"{len(result['productsShowingCategoryImage'])}")
        for pid in result["productsShowingCategoryImage"]:
            print(f"    {pid}")
    print()

    verdict = 0
    if result["noindex"]:
        print(f"FAIL: {result['noindex']} of {result['pagesMeasured']} product pages are "
              f"noindex, so no search engine can list them.")
        print("      Markup, price and availability are correct and unreachable — the "
              "crawl is denied before any of it matters.")
        print("      Fix: the owner turns this off in the Take App store settings. "
              "No code here can.")
        verdict = 1
    if result["pagesUnreadable"]:
        print(f"UNMEASURED: {result['pagesUnreadable']} product page(s) could not be read.")
        verdict = max(verdict, 2)
    if result["sharedImages"]:
        print(f"WARN: {len(result['sharedImages'])} image URL(s) serve more than one "
              f"product, so a customer sees the wrong picture for at least one item.")
    if result.get("productsShowingCategoryImage"):
        print(f"WARN: {len(result['productsShowingCategoryImage'])} product(s) serve the "
              f"category picture as their own, so the customer sees a category icon "
              f"where the bottle should be — on the card, in a WhatsApp preview and in "
              f"the structured data.")
    if not result["timezoneCorrect"]:
        print(f"WARN: the store reports timezone {result['timezone']}, not "
              f"{EXPECTED_TIMEZONE}, so opening hours and day boundaries fall in "
              f"another country.")
    if verdict == 0:
        print(f"PASS: all {result['pagesMeasured']} product pages are indexable "
              f"({result['indexable']} of {result['pagesMeasured']}).")
    print()
    print("This tool reads only. It cannot change a platform setting.")
    return verdict


def probe() -> dict:
    storefront = fetch(STOREFRONT)
    if storefront is None:
        return {"storefrontProducts": 0, "pagesMeasured": 0, "pagesUnreadable": 0,
                "indexable": 0, "noindex": 0, "withStructuredData": 0, "withPrice": 0,
                "sharedImages": [], "timezone": None, "timezoneCorrect": False,
                "rows": [], "unmeasured": True}
    ids = product_ids(storefront)
    pages = {pid: fetch(f"{STOREFRONT}/p/{pid}") for pid in ids}
    return check(storefront, pages)


def self_test() -> int:
    """Prove the judgement, not the network.

    Five cases. Each is a way this could quietly report the wrong thing:
    `noindex,follow` counted as indexable; a missing robots tag counted as
    blocked; a product listed twice counted twice; a shared image missed; a
    page that failed to load counted as indexable.
    """
    failures: list[str] = []

    def expect(name: str, got, want) -> None:
        if got != want:
            failures.append(f"{name}: got {got!r}, want {want!r}")

    expect("noindex,follow is blocked", is_noindex(
        '<meta name="robots" content="noindex,follow">'), True)
    expect("plain noindex is blocked", is_noindex(
        '<meta name="robots" content="noindex">'), True)
    expect("index,follow is allowed", is_noindex(
        '<meta name="robots" content="index,follow">'), False)
    expect("absent tag is allowed", is_noindex("<html><head></head></html>"), False)
    expect("none is blocked", is_noindex('<meta name="robots" content="none">'), True)

    store = (
        '<a href="https://take.app/pmcosmetics/c/ccc"><img src="https://cdn3.take.app/media/cat.jpg"></a>'
        '<a href="https://take.app/pmcosmetics/p/aaa">x</a>'
        '<a href="https://take.app/pmcosmetics/p/aaa">x again</a>'
        '<a href="https://take.app/pmcosmetics/p/bbb">y</a>'
        '<script type="application/ld+json">{"timezone":"Europe/Moscow"}</script>'
    )
    expect("repeat link is one product", product_ids(store), ["aaa", "bbb"])

    page_blocked = (
        '<meta name="robots" content="noindex">'
        '<script>{"@type":"Product","offers":{"@type":"Offer","price":1799,'
        '"priceCurrency":"EGP","availability":"https://schema.org/InStock"},'
        '"medias":[{"url":"https://cdn3.take.app/media/cat.jpg"}]}</script>'
    )
    page_open = (
        '<script>{"@type":"Product","offers":{"@type":"Offer","price":239,'
        '"priceCurrency":"EGP","availability":"https://schema.org/InStock"},'
        '"medias":[{"url":"https://cdn3.take.app/media/bottle.jpg"}]}</script>'
    )
    result = check(store, {"aaa": page_blocked, "bbb": page_open})
    expect("product count", result["storefrontProducts"], 2)
    expect("one blocked", result["noindex"], 1)
    expect("one indexable", result["indexable"], 1)
    expect("structured data found on both", result["withStructuredData"], 2)
    expect("price read", result["withPrice"], 2)
    expect("timezone read", result["timezone"], "Europe/Moscow")
    expect("timezone judged wrong", result["timezoneCorrect"], False)
    expect("distinct images are not shared", result["sharedImages"], [])
    expect("category image on a product is flagged",
           result["productsShowingCategoryImage"], ["aaa"])
    expect("product with its own image is not flagged",
           "bbb" not in result["productsShowingCategoryImage"], True)

    result = check(store, {"aaa": page_blocked, "bbb": None})
    expect("unreadable page is not counted", result["pagesMeasured"], 1)
    expect("unreadable page is reported", result["pagesUnreadable"], 1)
    expect("unreadable page is not indexable", result["indexable"], 0)

    shared = check(store, {"aaa": page_blocked, "bbb": page_blocked})
    expect("shared image detected", len(shared["sharedImages"]), 1)

    result = check(store, {"aaa": page_open, "bbb": page_open})
    expect("all-open store passes", result["noindex"], 0)
    expect("all-open store indexable", result["indexable"], 2)

    if failures:
        print(f"SELF-TEST FAILED — {len(failures)} problem(s)")
        for problem in failures:
            print(f"  - {problem}")
        return 1
    print("SELF-TEST PASS — noindex variants judged, absent tag allowed, repeat link "
          "collapsed, unreadable page not counted as indexable, shared image caught")
    return 0


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()
    if "--offline" in sys.argv:
        print("offline: no network read, so discoverability is UNMEASURED.")
        return 2
    result = probe()
    if "--json" in sys.argv:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("noindex", 1) == 0 else 1
    return report(result)


if __name__ == "__main__":
    raise SystemExit(main())
