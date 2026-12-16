"""Verify that the price corrections recorded in config/applied-price-corrections.json
are still the prices the public storefront actually shows.

The admin is not evidence: it answers from a draft. This reads the page a customer
reads, https://take.app/pmcosmetics, and requires every corrected price to be
present and every superseded price to be absent.

    python ops/verify_applied_prices.py            # live check
    python ops/verify_applied_prices.py --self-test   # offline, no network
"""

import json
import pathlib
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
AUDIT = ROOT / "config" / "storefront-price-audit.json"
APPLIED = ROOT / "config" / "applied-price-corrections.json"
STOREFRONT = "https://take.app/pmcosmetics"


def _money(v):
    return f"E£{v:,.2f}"


def check_structure(applied_path=APPLIED, audit_path=AUDIT):
    """Everything that can be proved without the network."""
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    applied = json.loads(applied_path.read_text(encoding="utf-8"))
    by_id = {p["id"]: p for p in audit["products"]}
    assert len(by_id) == 50, len(by_id)

    # the corrections can only be about products the audit actually lists
    for a in applied["prices"]:
        assert a["id"] in by_id, a["id"]
        assert by_id[a["id"]]["price"] == a["was"], (
            f"{a['id']}: correction says was {a['was']}, audit says {by_id[a['id']]['price']}"
        )

    # the wrong-priced set is exactly what was applied plus the one named exemption
    wrong = {p["id"] for p in audit["products"] if p["verdict"] in ("ABOVE_MARKET", "BELOW_MARKET")}
    applied_ids = {a["id"] for a in applied["prices"]}
    exempt = applied["notChanged"]["id"]
    assert exempt in wrong, "the exempted product is not one of the wrong-priced ones"
    assert applied["notChanged"]["price"] == by_id[exempt]["price"], "exempt entry does not match the audit"
    assert wrong == applied_ids | {exempt}, f"mismatch: {wrong ^ (applied_ids | {exempt})}"
    assert len(wrong) == len(applied["prices"]) + 1 == 16, (len(wrong), len(applied["prices"]))

    # every new price sits inside that product's own measured range
    for a in applied["prices"]:
        src = by_id[a["id"]]
        lo, hi = src["low"], src["high"]
        assert lo is not None and hi is not None, f"{a['id']} has no measured range"
        assert lo <= a["now"] <= hi, f"{a['id']} now={a['now']} outside {lo}-{hi}"
        if src["verdict"] == "ABOVE_MARKET":
            assert a["now"] < a["was"], f"{a['id']} moved the wrong way"
            assert a["now"] <= hi, f"{a['id']} still above the ceiling"
        if src["verdict"] == "BELOW_MARKET":
            assert a["now"] > a["was"], f"{a['id']} moved the wrong way"
            assert a["now"] >= lo, f"{a['id']} still below the floor"

    # a price must never be its own proof: the id set and the declared count agree
    assert applied["publishedCount"] == len(applied["prices"]), "publishedCount lies"

    return applied


def check_live(applied):
    """The same question, asked of the customer's page."""
    try:
        html = urllib.request.urlopen(STOREFRONT, timeout=60).read().decode("utf-8", "replace")
    except Exception as exc:  # network, not a data defect
        print(f"UNVERIFIED — could not reach {STOREFRONT}: {exc}")
        return None

    missing = [a["id"] for a in applied["prices"] if _money(a["now"]) not in html]
    stale = [a["id"] for a in applied["prices"] if _money(a["was"]) in html and a["was"] != a["now"]]

    print(f"corrected prices live on the public page: {len(applied['prices']) - len(missing)}/{len(applied['prices'])}")
    for pid in missing:
        print(f"  MISSING: {pid}")
    for pid in stale:
        print(f"  STALE OLD PRICE STILL SHOWING: {pid}")

    if missing or stale:
        return False
    print("OK — every corrected price is live and no old price survives")
    return True


def main(argv):
    if "--self-test" in argv:
        applied = check_structure()
        # the structural checks must reject a deliberately broken correction
        bad = json.loads(APPLIED.read_text(encoding="utf-8"))
        bad["prices"][0]["now"] = 99_999
        import tempfile, os
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump(bad, fh)
            tmp = fh.name
        try:
            try:
                check_structure(applied_path=pathlib.Path(tmp))
                raise AssertionError("a price outside its measured range was accepted")
            except AssertionError as exc:
                if "accepted" in str(exc):
                    raise
        finally:
            os.unlink(tmp)
        print(f"self-test: {len(applied['prices'])} corrections structurally sound, bad prices rejected")
        print("PASS (offline; run without --self-test for the live check)")
        return 0

    applied = check_structure()
    live = check_live(applied)
    if live is None:
        return 2
    return 0 if live else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
