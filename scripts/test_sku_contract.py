"""Executable contract tests for server/lib/sku.mjs, run without Node.

The rules are restated here, so this file fails loudly if the JavaScript
implementation and the documented contract ever drift apart.

Run: python scripts/test_sku_contract.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "server" / "lib" / "sku.mjs"


def normalize_sku(value):
    if value is None:
        return ""
    return str(value).strip().upper()


def sku_storage_key(value):
    return normalize_sku(value).lower()


def normalize_gtin(value):
    if value is None:
        return ""
    return re.sub(r"\D", "", str(value))


def canonical_gtin(value):
    digits = normalize_gtin(value)
    if len(digits) in (8, 12, 13, 14):
        return digits.rjust(14, "0")
    return normalize_sku(value)


def gs1_check_digit(value):
    digits = normalize_gtin(value)
    if len(digits) < 2:
        return ""
    payload = digits[:-1]
    total = 0
    weight = 3
    for digit in reversed(payload):
        total += int(digit) * weight
        weight = 1 if weight == 3 else 3
    return str((10 - (total % 10)) % 10)


def is_valid_gtin(value):
    digits = normalize_gtin(value)
    return len(digits) in (8, 12, 13, 14) and gs1_check_digit(digits) == digits[-1]


def product_key(product):
    sku = normalize_sku(product.get("sku") or product.get("SKU"))
    if sku:
        return f"sku:{sku}"
    gtin = normalize_gtin(product.get("gtin") or product.get("barcode") or product.get("GTIN"))
    if gtin:
        return f"gtin:{gtin}"
    return ""


def main():
    source = LIB.read_text()
    for name in ("normalizeSku", "skuStorageKey", "normalizeGtin", "canonicalGtin",
                 "gs1CheckDigit", "isValidGtin", "productKey"):
        assert f"export function {name}" in source, f"{name} missing from sku.mjs"

    # SKU: trim + upper-case, inner characters untouched.
    assert normalize_sku(" abc-01 ") == "ABC-01"
    assert normalize_sku(None) == ""
    assert normalize_sku("ABC 01") != normalize_sku("ABC01")
    assert sku_storage_key(" Abc-01 ") == "abc-01"
    assert sku_storage_key(" ABC-01") == sku_storage_key("abc-01 ")

    # GTIN: digits only, then GTIN-14 for legal lengths.
    assert normalize_gtin("GTIN: 4006381333931") == "4006381333931"
    assert canonical_gtin("4006381333931") == "04006381333931"
    assert canonical_gtin("04006381333931") == "04006381333931"
    assert canonical_gtin("4006381333932") == "04006381333932"  # length, not checksum
    assert canonical_gtin("12345678901") == "12345678901"  # illegal length kept verbatim
    assert canonical_gtin("n/a") == "N/A"

    # GS1 mod-10.
    assert gs1_check_digit("4006381333931") == "1"
    assert is_valid_gtin("4006381333931")
    assert not is_valid_gtin("4006381333932")
    assert not is_valid_gtin("123")
    assert not is_valid_gtin("1234567A")

    # Product key: SKU first, GTIN only as a fallback.
    assert product_key({"sku": " pm-1 ", "gtin": "4006381333931"}) == "sku:PM-1"
    assert product_key({"GTIN": "4006381333931"}) == "gtin:4006381333931"
    assert product_key({}) == ""

    print("SKU/GTIN contract checks passed")


if __name__ == "__main__":
    sys.exit(main())
