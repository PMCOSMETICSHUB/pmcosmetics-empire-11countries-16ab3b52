/**
 * Shared SKU / GTIN normalization rules.
 *
 * Every integration (Manus, Salla, WooCommerce, Supabase) compared raw SKU
 * strings, so " abc-01 " and "ABC-01" were treated as two different products
 * and GTIN variants ("GTIN: 123-456", "123 456") broke duplicate checks.
 * These helpers are the single source of truth for those keys.
 */

/** SKUs: trim outer whitespace and upper-case; inner characters are kept as-is
 * so "ABC 01" and "ABC01" stay distinct products. */
export function normalizeSku(value) {
  if (value === null || value === undefined) return "";
  return String(value).trim().toUpperCase();
}

/**
 * Storage form of a SKU key: the lower-case three-column fallback used when
 * Supabase has no normalized column yet (it lower-cases SKUs on write). Always
 * ASCII, so the three variants a trailing space can take
 * ("ABC-01", "abc-01", "abc-01 ") are one value.
 */
export function skuStorageKey(value) {
  return normalizeSku(value).toLowerCase();
}

/** GTIN/barcodes: keep digits only (drops "GTIN:", spaces, dashes). */
export function normalizeGtin(value) {
  if (value === null || value === undefined) return "";
  return String(value).replace(/\D/g, "");
}

/**
 * Canonical GTIN: the 14-digit GTIN-14 form of an 8/12/13/14-digit value,
 * otherwise the raw value (so invalid input never masquerades as a valid GTIN).
 * Used for cross-source duplicate detection.
 */
export function canonicalGtin(value) {
  const digits = normalizeGtin(value);
  return [8, 12, 13, 14].includes(digits.length) ? digits.padStart(14, "0") : normalizeSku(value);
}

/**
 * GS1 mod-10 check digit for a GTIN without its check digit.
 * Returns "" when the input is too short or not numeric.
 */
export function gs1CheckDigit(value) {
  const digits = normalizeGtin(value);
  if (!digits || digits.length < 2) return "";
  const payload = digits.slice(0, -1);
  let sum = 0;
  let weight = 3;
  for (let i = payload.length - 1; i >= 0; i -= 1) {
    sum += Number(payload[i]) * weight;
    weight = weight === 3 ? 1 : 3;
  }
  return String((10 - (sum % 10)) % 10);
}

/** EAN-8 / UPC-A / EAN-13 / GTIN-14 check digit validation. */
export function isValidGtin(value) {
  const digits = normalizeGtin(value);
  if (![8, 12, 13, 14].includes(digits.length)) return false;
  return gs1CheckDigit(digits) === digits.at(-1);
}

/** Stable key for de-duplicating a product across sources.
 * SKU is the primary key; GTIN is only a fallback. Two records whose SKUs match
 * but whose GTINs differ are treated as the same product on purpose — the SKU is
 * what the stores and the evidence gate are keyed on. */
export function productKey(product) {
  const sku = normalizeSku(product?.sku ?? product?.SKU);
  if (sku) return `sku:${sku}`;
  const gtin = normalizeGtin(product?.gtin ?? product?.barcode ?? product?.GTIN);
  if (gtin) return `gtin:${gtin}`;
  return "";
}
