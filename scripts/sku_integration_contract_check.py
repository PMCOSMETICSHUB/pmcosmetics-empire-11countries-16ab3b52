"""Static checks for the SKU normalizer adopted across the integrations.

Run: python scripts/sku_integration_contract_check.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "server" / "lib" / "sku.mjs"
INTEGRATIONS = [
    ROOT / "server" / "integrations" / name
    for name in ("manus.mjs", "salla.mjs", "woocommerce.mjs", "supabase.mjs")
]
EXPORTS = (
    "normalizeSku",
    "skuStorageKey",
    "normalizeGtin",
    "canonicalGtin",
    "gs1CheckDigit",
    "isValidGtin",
    "productKey",
)
# Comparisons that bypassed the shared rules.
RAW_COMPARISONS = (
    'String(sku || "").trim()',
    'String(item.sku ?? item.SKU ?? "").trim()',
    'String(product.sku).trim()',
)


def main():
    assert LIB.exists(), "server/lib/sku.mjs missing"
    source = LIB.read_text()
    for name in EXPORTS:
        assert f"export function {name}" in source, f"{name} not exported"

    for path in INTEGRATIONS:
        text = path.read_text()
        assert 'from "../lib/sku.mjs"' in text, f"{path.name} does not import the normalizer"
        assert text.count('"../lib/sku.mjs"') == 1, f"{path.name} imports it more than once"
        lines = text.splitlines()
        import_line = next(i for i, line in enumerate(lines) if "../lib/sku.mjs" in line)
        for i, line in enumerate(lines[:import_line]):
            assert line.startswith(("import ", "//", "*", "/*", " ")) or not line.strip(), (
                f"{path.name}: statement before the import on line {i + 1}"
            )
        for raw in RAW_COMPARISONS:
            assert raw not in text, f"{path.name} still does raw SKU comparison: {raw}"
        assert re.search(r"\n{3,}", text) is None, f"{path.name} has stray blank-line runs"

    print("integration normalizer checks passed")


if __name__ == "__main__":
    sys.exit(main())
